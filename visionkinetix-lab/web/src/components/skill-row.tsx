import type { Rated } from "@/lib/assess";
import { pct } from "@/lib/format";
import { LevelTag } from "./ui";

/**
 * One skill: the success rate (dot), the range it could really be given how few plays we saw (band), and the goal (tick).
 * The band is the point. A dot on its own would look far more certain than one game allows.
 */
export function RangeMeter({ r, target }: { r: Rated; target: number }) {
  if (r.rate === null) return <div aria-hidden className="h-6"><div className="relative top-[11px] h-0.5 bg-line" /></div>;
  const tone = r.level === "strength" ? "bg-green" : r.level === "priority" ? "bg-amber" : "bg-ink";
  return (
    <div role="img" aria-label={`${pct(r.rate)} success, likely between ${pct(r.lo!)} and ${pct(r.hi!)}. Goal ${pct(target)}.`} title={`${pct(r.rate)}, likely ${pct(r.lo!)} to ${pct(r.hi!)}`} className="relative h-6">
      <div className="absolute inset-x-0 top-[11px] h-0.5 bg-line" />
      <div className={`absolute top-[9px] h-1.5 rounded-full opacity-35 ${tone}`} style={{ left: `${r.lo! * 100}%`, width: `${(r.hi! - r.lo!) * 100}%` }} />
      <div className="absolute top-0.5 h-5 w-0.5 bg-dim" style={{ left: `calc(${target * 100}% - 1px)` }} />
      <div className={`absolute top-1.5 size-3 -translate-x-1/2 rounded-full ring-2 ring-bg ${tone}`} style={{ left: `${r.rate * 100}%` }} />
    </div>
  );
}

const SURE = { none: "", low: "Early read", medium: "Fairly sure", high: "Sure" } as const;

export function SkillRow({ label, r, target, summary, blind, children }: { label: string; r: Rated; target: number; summary: string; blind?: string; children?: React.ReactNode }) {
  return (
    <li className="grid gap-x-6 gap-y-1 py-4 sm:grid-cols-[1fr_1fr]">
      <div><div className="flex items-baseline justify-between gap-3 sm:justify-start"><h3 className="text-2xl">{label}</h3><LevelTag level={r.level} /></div><p className="mt-1 text-sm text-dim">{summary}</p></div>
      <div className="self-center">
        <RangeMeter r={r} target={target} />
        {r.rate !== null && <p className="flex justify-between text-sm text-dim"><span><b className="num text-ink">{pct(r.rate)}</b>, likely <span className="num">{pct(r.lo!)}</span> to <span className="num">{pct(r.hi!)}</span></span><span>{SURE[r.confidence]}</span></p>}
      </div>
      {(children || blind) && <div className="sm:col-span-2">{children}{blind && <p className="mt-1 text-sm text-faint">{blind}</p>}</div>}
    </li>
  );
}

export function MeterKey() {
  return <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-dim"><span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-ink" />Seen on film</span><span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-6 rounded-full bg-ink opacity-35" />Where it likely sits</span><span className="inline-flex items-center gap-1.5"><span className="h-4 w-0.5 bg-dim" />Goal</span></p>;
}
