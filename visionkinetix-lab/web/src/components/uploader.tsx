"use client";
import { Pause, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { bytes, eta } from "@/lib/format";
import { CantShrink, type Ready, forget, saved, shrink, tidy } from "@/lib/shrink";
import type { Range } from "@/lib/shrink-plan";
import { type Tick, uploadFilm } from "@/lib/uploader";
import { Problem } from "./form";

/** Files picked on the "new film" form, waiting for the film page to send them. Lives as long as the tab. */
export const handoff = new Map<string, { file: File; range: Range }>();
const WHOLE: Range = { start: 0, end: null }, ASK_ABOVE = 1.5e9;

/** Shrinks the film on this device, then sends the small copy. Falls back to the full file when this browser can't. */
export function Uploader({ filmId, resume }: { filmId: string; resume?: { name: string; size: number; have: number } | null }) {
  const [t, setT] = useState<Tick | null>(null), [err, setErr] = useState<string | null>(null), [file, setFile] = useState<File | null>(null), [paused, setPaused] = useState(false);
  const [small, setSmall] = useState<{ p: number; left: number | null } | null>(null), [ask, setAsk] = useState<{ file: File; why: string } | null>(null), [was, setWas] = useState<number | null>(null);
  const ac = useRef<AbortController | null>(null), input = useRef<HTMLInputElement>(null), ready = useRef<Ready | null>(null), router = useRouter();

  /** Runs `work` as the only thing going on, with the screen kept awake. */
  async function solo(work: (s: AbortSignal, live: () => boolean) => Promise<void>) {
    ac.current?.abort(); const me = (ac.current = new AbortController()); setErr(null); setPaused(false); setAsk(null);
    let lock: { release(): Promise<void> } | null = null;
    try { lock = await navigator.wakeLock?.request("screen"); } catch { /* the screen may sleep; the upload resumes anyway */ }
    try { await work(me.signal, () => ac.current === me); }
    catch (e) { if (ac.current !== me) return; if (me.signal.aborted) setPaused(true); else setErr((e as Error).message); }
    finally { void lock?.release(); }
  }
  async function send(r: Ready, s: AbortSignal, live: () => boolean) {
    ready.current = r; setFile(r.file); setSmall(null);
    await uploadFilm(filmId, r.file, s, (x) => { if (live()) setT(x); }, r.start);
    handoff.delete(filmId); void forget(filmId); router.refresh();
  }
  const sendFull = (f: File) => solo((s, live) => send({ file: f, start: 0 }, s, live));

  async function start(f: File, range: Range) {
    // Someone who was already partway through sending a full file picks it again to finish it.
    if (resume && resume.have > 0 && f.name === resume.name && f.size === resume.size) return sendFull(f);
    if (resume && resume.have > 0 && !confirm(`This isn't the file you started with (${resume.name}). Start over with this one?`)) return;
    await solo(async (s, live) => {
      setT(null); setFile(f); setWas(null); setSmall({ p: 0, left: null }); const t0 = Date.now(); let r: Ready;
      try { r = await shrink(filmId, f, range, s, (p) => { if (live()) setSmall({ p, left: p > 0.01 && Date.now() - t0 > 4000 ? ((Date.now() - t0) / 1000 / p) * (1 - p) : null }); }); setWas(f.size); }
      catch (e) {
        if (!(e instanceof CantShrink)) { setSmall(null); throw e; }
        if (!live()) return;
        const cut = range.start > 0 || range.end !== null;
        if (e.why !== "small" && (f.size > ASK_ABOVE || cut)) { setSmall(null); setFile(null); setAsk({ file: f, why: `${REASON[e.why] ?? REASON.failed}${cut ? " We also can't cut it here, so the whole recording would be sent." : ""}` }); return; }
        r = { file: f, start: 0 };
      }
      if (live()) await send(r, s, live);
    });
  }
  useEffect(() => {
    void tidy(); let gone = false; const h = handoff.get(filmId);
    if (h) void start(h.file, h.range); else void saved(filmId).then((r) => { if (r && !gone && !ac.current) void solo((s, live) => send(r, s, live)); });
    return () => { gone = true; ac.current?.abort(); ac.current = null; };
  }, [filmId]);     // eslint-disable-line react-hooks/exhaustive-deps
  const shrinking = !!small && !paused && !err, busy = shrinking || (!!t && !paused && !err);
  useEffect(() => { if (!busy) return; const h = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener("beforeunload", h); return () => removeEventListener("beforeunload", h); }, [busy]);

  const p = small ? small.p : t ? t.sent / t.total : 0, going = !!small || !!t;
  return (
    <section className="card p-5" aria-label="Upload">
      <input ref={input} type="file" accept="video/*,.mkv,.mts,.ts" className="sr-only" tabIndex={-1} aria-hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void start(f, WHOLE); e.target.value = ""; }} data-testid="file" />
      {ask ? (
        <div className="flex flex-col items-start gap-4">
          <p><b>{ask.why}</b> You can send the full {bytes(ask.file.size)} instead. It works the same, it just takes longer.</p>
          <div className="flex flex-wrap gap-3"><button className="btn-red" onClick={() => void sendFull(ask.file)}><Upload aria-hidden className="size-4" />Send {bytes(ask.file.size)}</button><button className="btn-line" onClick={() => input.current?.click()}>Choose another file</button></div>
        </div>
      ) : !going ? (
        <div className="flex flex-col items-start gap-4">
          <p>{resume && resume.have > 0 ? <>Upload stopped partway through <b>{resume.name}</b>. Pick the same file to finish.</> : "Pick the recording. Big files are fine. We make a small copy on this device first and only send that."}</p>
          {err && <Problem>{err}</Problem>}
          <button className="btn-red" onClick={() => input.current?.click()}><Upload aria-hidden className="size-4" />{resume && resume.have > 0 ? "Continue upload" : "Choose video file"}</button>
        </div>
      ) : (
        <>
          <div className="flex items-baseline justify-between gap-4"><b className="truncate">{file?.name}</b><span className="num shrink-0 text-2xl font-bold" data-testid="pct">{Math.floor(p * 100)}%</span></div>
          <div role="progressbar" aria-label={small ? "Making it smaller" : "Upload"} aria-valuenow={Math.floor(p * 100)} aria-valuemin={0} aria-valuemax={100} className="mt-3 h-1.5 overflow-hidden rounded-full bg-line"><div className={`h-full transition-[width] ${small ? "bg-ink" : "bg-green"}`} style={{ width: `${p * 100}%` }} /></div>
          <div className="mt-3 flex min-h-11 items-center justify-between gap-4 text-sm text-dim">
            <span aria-live="polite">{small ? (paused || err ? "Stopped." : <>Step 1 of 2: making it smaller{small.left !== null && <>, {eta(small.left)} left</>}</>) : paused ? "Paused. Your progress is saved." : err ? "Stopped. Your progress is saved." : t!.state === "waiting" ? "Connection dropped. Trying again." : t!.state === "finishing" ? "Checking the file" : <>{was ? "Step 2 of 2: " : ""}{bytes(t!.sent)} of {bytes(t!.total)}{t!.bps > 0 && <>, {eta((t!.total - t!.sent) / t!.bps)} left</>}</>}</span>
            {shrinking && file && <button className="btn-line" onClick={() => void sendFull(file)}>Send full file instead</button>}
            {!small && busy && t?.state !== "finishing" && <button className="btn-line" onClick={() => ac.current?.abort()}><Pause aria-hidden className="size-4" />Pause</button>}
            {(paused || err) && file && <button className="btn-red" onClick={() => { const r = ready.current; if (r && !small) void solo((s, live) => send(r, s, live)); else void start(file, handoff.get(filmId)?.range ?? WHOLE); }}>{small ? "Start again" : "Continue"}</button>}
          </div>
          {err && <Problem>{err}</Problem>}
          {was && !small && file && <p className="mt-2 text-sm text-dim" data-testid="saved">{bytes(was)} is now {bytes(file.size)}. Sound and location were left out.</p>}
          {busy && <p className="mt-2 text-sm text-dim">{small ? "Keep this page open and on screen." : "Keep this page open until it finishes."}</p>}
        </>
      )}
    </section>
  );
}

const REASON: Record<string, string> = {
  unsupported: "This browser can't shrink this video.", unreadable: "This browser can't open this video to shrink it.",
  space: "This device is too full to make a small copy.", range: "The part you picked is too short, or past the end of the recording.", failed: "Shrinking this video didn't work on this device.",
};
