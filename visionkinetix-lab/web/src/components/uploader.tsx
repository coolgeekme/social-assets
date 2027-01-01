"use client";
import { Pause, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { bytes, eta } from "@/lib/format";
import { type Tick, uploadFilm } from "@/lib/uploader";
import { Problem } from "./form";

/** Files picked on the "new film" form, waiting for the film page to send them. Lives as long as the tab. */
export const handoff = new Map<string, File>();

export function Uploader({ filmId, resume }: { filmId: string; resume?: { name: string; size: number; have: number } | null }) {
  const [t, setT] = useState<Tick | null>(null), [err, setErr] = useState<string | null>(null), [file, setFile] = useState<File | null>(null), [paused, setPaused] = useState(false);
  const ac = useRef<AbortController | null>(null), input = useRef<HTMLInputElement>(null), router = useRouter();

  async function start(f: File) {
    if (resume && resume.have > 0 && (f.name !== resume.name || f.size !== resume.size) && !confirm(`This isn't the file you started with (${resume.name}). Start over with this one?`)) return;
    ac.current?.abort(); const me = (ac.current = new AbortController()); handoff.set(filmId, f); setFile(f); setErr(null); setPaused(false);
    let lock: { release(): Promise<void> } | null = null;
    try { lock = await navigator.wakeLock?.request("screen"); } catch { /* the screen may sleep; the upload resumes anyway */ }
    try { await uploadFilm(filmId, f, me.signal, (x) => { if (ac.current === me) setT(x); }); handoff.delete(filmId); router.refresh(); }
    catch (e) { if (ac.current !== me) return; if (me.signal.aborted) setPaused(true); else setErr((e as Error).message); }
    finally { void lock?.release(); }
  }
  useEffect(() => { const f = handoff.get(filmId); if (f) void start(f); return () => { ac.current?.abort(); ac.current = null; }; }, [filmId]);     // eslint-disable-line react-hooks/exhaustive-deps
  const busy = !!t && !paused && !err;
  useEffect(() => { if (!busy) return; const h = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener("beforeunload", h); return () => removeEventListener("beforeunload", h); }, [busy]);

  const p = t ? t.sent / t.total : 0;
  return (
    <section className="card p-5" aria-label="Upload">
      <input ref={input} type="file" accept="video/*,.mkv,.mts,.ts" className="sr-only" tabIndex={-1} aria-hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void start(f); e.target.value = ""; }} data-testid="file" />
      {!t ? (
        <div className="flex flex-col items-start gap-4">
          <p>{resume && resume.have > 0 ? <>Upload stopped partway through <b>{resume.name}</b>. Pick the same file and it continues from where it was.</> : "Pick the recording. Big files are fine. If the connection drops, it continues where it stopped."}</p>
          <button className="btn-red" onClick={() => input.current?.click()}><Upload aria-hidden className="size-4" />{resume && resume.have > 0 ? "Continue upload" : "Choose video file"}</button>
        </div>
      ) : (
        <>
          <div className="flex items-baseline justify-between gap-4"><b className="truncate">{file?.name}</b><span className="num shrink-0 text-2xl font-bold" data-testid="pct">{Math.floor(p * 100)}%</span></div>
          <div role="progressbar" aria-label="Upload" aria-valuenow={Math.floor(p * 100)} aria-valuemin={0} aria-valuemax={100} className="mt-3 h-1.5 overflow-hidden rounded-full bg-line"><div className="h-full bg-green transition-[width]" style={{ width: `${p * 100}%` }} /></div>
          <div className="mt-3 flex min-h-11 items-center justify-between gap-4 text-sm text-dim">
            <span aria-live="polite">{paused ? "Paused. Your progress is saved." : err ? "Stopped. Your progress is saved." : t.state === "waiting" ? "Connection dropped. Trying again." : t.state === "finishing" ? "Checking the file" : <>{bytes(t.sent)} of {bytes(t.total)}{t.bps > 0 && <>, {eta((t.total - t.sent) / t.bps)} left</>}</>}</span>
            {busy && t.state !== "finishing" && <button className="btn-line" onClick={() => ac.current?.abort()}><Pause aria-hidden className="size-4" />Pause</button>}
            {(paused || err) && file && <button className="btn-red" onClick={() => void start(file)}>Continue</button>}
          </div>
          {err && <Problem>{err}</Problem>}
          {busy && <p className="mt-2 text-sm text-dim">Keep this page open until it finishes.</p>}
        </>
      )}
    </section>
  );
}
