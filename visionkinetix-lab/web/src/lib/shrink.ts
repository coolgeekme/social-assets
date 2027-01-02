"use client";
import type { Ask, Range, Say, Why } from "./shrink-plan";

/** A film ready to send. `start` is where it begins in the family's own copy. */
export type Ready = { file: File; start: number };
export class CantShrink extends Error { constructor(public why: Why, detail?: string) { super(detail ?? why); } }

const QUIET_MS = 90_000, KEEP_MS = 3 * 864e5;
const note = (id: string) => `small:${id}`;
const folder = async () => (await navigator.storage.getDirectory()).getDirectoryHandle("film", { create: true });
const able = () => typeof VideoEncoder !== "undefined" && typeof VideoDecoder !== "undefined" && !!navigator.storage?.getDirectory;

/** Makes the small copy on this device. Rejects with CantShrink when this browser or file can't, so the caller can offer the full file. */
export async function shrink(id: string, file: File, range: Range, signal: AbortSignal, onAt: (p: number, bytes: number) => void): Promise<Ready> {
  if (!able()) throw new CantShrink("unsupported");
  await forget(id);
  const w = new Worker(new URL("./shrink.worker.ts", import.meta.url), { type: "module" });
  let quiet: ReturnType<typeof setTimeout> | undefined;
  try {
    const done = await new Promise<{ start: number }>((ok, no) => {
      const wait = () => { clearTimeout(quiet); quiet = setTimeout(() => no(new CantShrink("failed", "stopped making progress")), QUIET_MS); };
      signal.addEventListener("abort", () => no(new DOMException("stopped", "AbortError")), { once: true }); signal.throwIfAborted(); wait();
      w.onmessage = (e: MessageEvent<Say>) => { const m = e.data; wait(); if (m.kind === "at") onAt(m.p, m.bytes); else if (m.kind === "done") ok(m); else no(new CantShrink(m.why, m.detail)); };
      w.onerror = (e) => no(new CantShrink("failed", e.message));
      w.postMessage({ file, out: `${id}.mp4`, ...range } satisfies Ask);
    });
    // Written last, so a half-finished copy is never mistaken for a whole one.
    localStorage.setItem(note(id), JSON.stringify({ name: file.name, start: done.start, at: Date.now() }));
    return (await saved(id))!;
  } catch (e) { w.terminate(); await forget(id); throw e; }
  finally { clearTimeout(quiet); w.terminate(); }
}

/** The small copy from an earlier visit, if it was finished. Lets an upload continue without picking the file again. */
export async function saved(id: string): Promise<Ready | null> {
  try {
    const n = JSON.parse(localStorage.getItem(note(id)) ?? "null") as { name: string; start: number; at: number } | null; if (!n) return null;
    const f = await (await (await folder()).getFileHandle(`${id}.mp4`)).getFile();
    return f.size ? { file: new File([f], n.name, { type: "video/mp4", lastModified: n.at }), start: n.start } : null;
  } catch { return null; }
}

export async function forget(id: string) {
  try { localStorage.removeItem(note(id)); await (await folder()).removeEntry(`${id}.mp4`); } catch { /* nothing there, or still closing; tidy() gets it later */ }
}

/** Removes small copies whose upload never finished. */
export async function tidy() {
  if (!navigator.storage?.getDirectory) return;
  try {
    const d = await folder();
    for await (const [name, h] of (d as unknown as { entries(): AsyncIterable<[string, FileSystemFileHandle]> }).entries()) if (Date.now() - (await h.getFile()).lastModified > KEEP_MS) await forget(name.replace(/\.mp4$/, ""));
  } catch { /* another tab is using it */ }
}
