"use client";
import { ArrowDown, ArrowUp, CircleDashed, FileVideo, Minus } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Assessment, Film, Obs } from "@/lib/queries";
import { clock } from "@/lib/format";
import type { Skill } from "@/lib/sports";

const MARK = { 1: [ArrowUp, "text-green", "Good"], [-1]: [ArrowDown, "text-amber", "Work on it"], 0: [Minus, "text-dim", "No call"] } as const;
const mark = (p: number) => MARK[(p > 0 ? 1 : p < 0 ? -1 : 0) as 1 | -1 | 0];

/** Timeline, play list, and a player for the family's own copy of the film (ours is already deleted). */
export function Plays({ film, a, obs, skills, start }: { film: Film; a: Assessment; obs: Obs[]; skills: Skill[]; start: number | null }) {
  const [filter, setFilter] = useState("all"), [src, setSrc] = useState<string | null>(null), [cur, setCur] = useState<number | null>(start), vid = useRef<HTMLVideoElement>(null), pick = useRef<HTMLInputElement>(null), list = useRef<HTMLDivElement>(null);
  const dur = a.coverage.duration_s, at = (t: number) => `${((t - a.coverage.start_s) / dur) * 100}%`, tested = obs.filter((o) => o.status === "tested"), early = obs.filter((o) => o.status !== "tested"), yt = film.provider === "youtube" ? film.source_url : null;
  const shown = useMemo(() => tested.filter((o) => filter === "all" || o.skill === filter), [tested, filter]);
  const has = skills.filter((s) => tested.some((o) => o.skill === s.id));
  useEffect(() => () => { if (src) URL.revokeObjectURL(src); }, [src]);
  useEffect(() => { if (start !== null) list.current?.querySelector(`[data-t="${nearest(obs, start)}"]`)?.scrollIntoView({ block: "center" }); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const seek = (t: number) => { setCur(t); const v = vid.current; if (v) { v.currentTime = Math.max(0, t - 2); void v.play().catch(() => undefined); v.scrollIntoView({ block: "nearest", behavior: "smooth" }); } };

  const row = (o: Obs) => {
    const [I, c, l] = mark(o.polarity), on = cur !== null && Math.abs(cur - o.t0) < 0.06;
    const inner = <><span className="num w-14 shrink-0 font-bold">{clock(o.t0)}</span><I aria-label={l} className={`size-4 shrink-0 ${c}`} strokeWidth={2.5} /><span className="min-w-0 flex-1">{o.note}</span>{o.status === "tested" && <span className="num shrink-0 text-sm text-dim" title="How often this kind of call was right on test games">{Math.round(o.conf * 100)}%</span>}</>;
    const cls = `flex min-h-11 w-full items-center gap-3 px-2 py-2 text-left ${on ? "bg-raise" : "hover:bg-card"}`;
    return <li key={o.id} data-t={o.t0}>{yt && !src ? <a className={cls} href={`${yt}&t=${Math.max(0, Math.floor(o.t0) - 2)}s`} target="_blank" rel="noreferrer">{inner}</a> : <button className={cls} onClick={() => seek(o.t0)}>{inner}</button>}</li>;
  };

  return (
    <div className="space-y-10">
      <section aria-label="Timeline">
        <div className="flex items-baseline justify-between gap-4"><h2 className="text-3xl">When we saw them</h2><span className="num text-sm text-dim">{clock(a.coverage.confirmed_s)} of {clock(dur)}</span></div>
        <div className="relative mt-4 h-14">
          <div className="absolute inset-x-0 top-8 h-2 rounded-full bg-line" />
          {a.coverage.spans.map(([x, y]) => <div key={x} title={`On film ${clock(x)} to ${clock(y)}`} className="absolute top-8 h-2 rounded-full bg-dim" style={{ left: at(x), width: `max(2px, ${((y - x) / dur) * 100}%)` }} />)}
          {tested.filter((o) => o.polarity).map((o) => { const [I, c] = mark(o.polarity); return <button key={o.id} onClick={() => seek(o.t0)} title={`${clock(o.t0)} ${o.note}`} aria-label={`${clock(o.t0)} ${o.note}`} className={`absolute top-0 grid h-8 w-6 -translate-x-1/2 place-items-center ${c}`} style={{ left: at(o.t0) }}><I className="size-4" strokeWidth={3} /></button>; })}
        </div>
        <p className="text-sm text-dim">Gray bar: confirmed on film. Arrows: plays that count toward a skill. Gaps are bench time, off-camera time, or moments we weren&apos;t sure who it was.</p>
      </section>

      <section aria-label="Plays">
        <h2 className="text-3xl">Plays</h2>
        {src ? <video ref={vid} src={src} controls playsInline className="mt-4 max-h-[60vh] w-full bg-black" onError={() => setSrc(null)} onLoadedMetadata={() => cur !== null && seek(cur)} />
          : <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2"><button className="btn-line" onClick={() => pick.current?.click()}><FileVideo aria-hidden className="size-4" />Watch with your own copy</button><span className="text-sm text-dim">{yt ? "Times open the YouTube video. Or play your file here. It stays on this device." : "Pick the recording from this device and every time below jumps to that play. It isn't uploaded."}</span></div>}
        <input ref={pick} type="file" accept="video/*,.mkv" className="sr-only" tabIndex={-1} aria-hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) setSrc(URL.createObjectURL(f)); }} />
        {has.length > 1 && <div role="group" aria-label="Filter by skill" className="no-bar -mx-5 mt-4 flex gap-2 overflow-x-auto px-5">{[{ id: "all", label: "All" }, ...has].map((s) => <button key={s.id} aria-pressed={filter === s.id} onClick={() => setFilter(s.id)} className={`min-h-11 shrink-0 rounded-sm border px-3 text-sm font-bold ${filter === s.id ? "border-ink bg-ink text-bg" : "border-line2 text-dim hover:text-ink"}`}>{s.label}</button>)}</div>}
        <div ref={list}>{shown.length ? <><p className="mt-4 text-sm text-dim">The percentage is how often that kind of call was right on computer-generated test games.</p><ul className="mt-3 divide-y divide-line border-y border-line">{shown.map(row)}</ul></> : <p className="mt-4 text-dim">No plays cleared the bar for this film.</p>}</div>
      </section>

      {early.length > 0 && (
        <details className="card p-4"><summary className="flex min-h-8 items-center gap-2 font-bold"><CircleDashed aria-hidden className="size-4 text-dim" />{early.length} more plays we&apos;re not sure about</summary>
          <p className="mt-2 max-w-prose text-sm text-dim">These were close calls, or kinds of plays the analyzer isn&apos;t accurate enough at yet. They don&apos;t count toward any skill or pick any training.</p>
          <ul className="mt-3 divide-y divide-line">{early.map(row)}</ul></details>
      )}
    </div>
  );
}

const nearest = (o: Obs[], t: number) => o.reduce<number | null>((b, x) => (b === null || Math.abs(x.t0 - t) < Math.abs(b - t) ? x.t0 : b), null);
