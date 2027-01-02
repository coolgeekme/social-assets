"use client";
import { ApiError, api } from "./client";

type Begin = { upload_id: string; mode: "local" | "s3"; part_size: number; parts: number; have: number[] };
export type Tick = { sent: number; total: number; bps: number; state: "starting" | "sending" | "waiting" | "finishing" };

export const fingerprint = (f: File) => `${f.name}|${f.size}|${f.lastModified}`.slice(0, 200);
const sleep = (ms: number, s: AbortSignal) => new Promise<void>((ok, no) => { const t = setTimeout(ok, ms); s.addEventListener("abort", () => { clearTimeout(t); no(new DOMException("stopped", "AbortError")); }, { once: true }); });
const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");

/**
 * Sends a file in parts, three at a time, and only the parts the server doesn't have yet.
 * Reading happens one part at a time, so a 15 GB file never sits in memory.
 */
export async function uploadFilm(filmId: string, file: File, signal: AbortSignal, onTick: (t: Tick) => void, start = 0): Promise<void> {
  onTick({ sent: 0, total: file.size, bps: 0, state: "starting" });
  const b = await api<Begin>(`/api/films/${filmId}/upload`, "POST", { name: file.name, size: file.size, fingerprint: fingerprint(file), start_s: start });
  const size = (n: number) => Math.min(b.part_size, file.size - (n - 1) * b.part_size), have = new Set(b.have);
  const todo = Array.from({ length: b.parts }, (_, i) => i + 1).filter((n) => !have.has(n));
  let done = [...have].reduce((a, n) => a + size(n), 0), waiting = 0;
  const marks: [number, number][] = [[Date.now(), done]], urls = new Map<number, string>();
  const tick = (state: Tick["state"]) => {
    marks.push([Date.now(), done]); while (marks.length > 2 && marks[0][0] < Date.now() - 20000) marks.shift();
    const dt = (marks.at(-1)![0] - marks[0][0]) / 1000;
    onTick({ sent: done, total: file.size, bps: dt > 0.5 ? (done - marks[0][1]) / dt : 0, state });
  };
  tick("sending");

  async function send(n: number) {
    const blob = file.slice((n - 1) * b.part_size, (n - 1) * b.part_size + size(n));
    for (let tries = 0; ; tries++) {
      signal.throwIfAborted();
      try {
        if (b.mode === "s3") {
          if (!urls.has(n)) for (const [k, u] of Object.entries((await api<{ urls: Record<string, string> }>(`/api/uploads/${b.upload_id}/sign`, "POST", { parts: todo.filter((x) => x >= n).slice(0, 12) })).urls)) urls.set(Number(k), u);
          const r = await fetch(urls.get(n)!, { method: "PUT", body: blob, signal });
          if (!r.ok) { urls.delete(n); throw new ApiError("Storage refused a part.", r.status); }
        } else {
          // Send the slice, not the bytes just read for the checksum: the browser then streams it from disk and keeps no copy.
          const sum = crypto.subtle ? hex(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer())) : null;
          const r = await fetch(`/api/uploads/${b.upload_id}/parts/${n}`, { method: "PUT", body: blob, signal, headers: { "content-type": "application/octet-stream", ...(sum ? { "x-part-sha256": sum } : {}) } });
          if (!r.ok) { const j = await r.json().catch(() => ({})); throw new ApiError(j.error ?? "A part failed.", r.status, j.code); }
        }
        done += size(n); tick("sending"); return;
      } catch (e) {
        if (signal.aborted) throw e;
        if (e instanceof ApiError && [401, 403, 404, 409, 507].includes(e.status) && b.mode === "local") throw e;      // won't get better by retrying
        if (tries >= 40) throw new ApiError("The connection kept dropping. Your progress is saved. Pick the same file to continue.", 0);
        waiting++; tick("waiting");
        await sleep(Math.min(30000, 800 * 2 ** Math.min(tries, 5)) * (0.7 + Math.random() * 0.6), signal).finally(() => waiting--);
      }
    }
  }
  const q = [...todo];
  await Promise.all(Array.from({ length: 3 }, async () => { for (let n = q.shift(); n; n = q.shift()) await send(n); }));
  tick("finishing");
  await api(`/api/uploads/${b.upload_id}/complete`, "POST");
}
