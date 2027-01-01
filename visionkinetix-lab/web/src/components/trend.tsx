"use client";
import { useState } from "react";
import type { SkillState } from "@/lib/assess";
import { date, pct } from "@/lib/format";

/** Success rate per game for one skill, on a fixed 0 to 100% scale so charts compare across skills. */
export function Trend({ s }: { s: SkillState }) {
  const pts = s.history.filter((h) => h.rate !== null), [hi, setHi] = useState<number | null>(null);
  if (pts.length < 2) return null;
  const W = 300, H = 88, x = (i: number) => 8 + (i * (W - 16)) / (pts.length - 1), y = (v: number) => 8 + (1 - v) * (H - 16), at = hi ?? pts.length - 1, p = pts[at];
  return (
    <figure className="mt-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full overflow-visible" role="img" aria-label={`${s.skill.label} by game: ${pts.map((q) => `${q.title} ${pct(q.rate!)}`).join(", ")}`} onPointerLeave={() => setHi(null)}
        onPointerMove={(e) => { const b = e.currentTarget.getBoundingClientRect(); setHi(Math.max(0, Math.min(pts.length - 1, Math.round(((e.clientX - b.left) / b.width) * (pts.length - 1))))); }}>
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="#27272a" /><line x1={0} x2={W} y1={y(s.skill.target)} y2={y(s.skill.target)} stroke="#3f3f46" />
        {hi !== null && <line x1={x(at)} x2={x(at)} y1={0} y2={H} stroke="#3f3f46" />}
        <polyline points={pts.map((q, i) => `${x(i)},${y(q.rate!)}`).join(" ")} fill="none" stroke="#fafafa" strokeWidth={2} strokeLinejoin="round" />
        {pts.map((q, i) => <circle key={q.film_id} cx={x(i)} cy={y(q.rate!)} r={i === at ? 5 : 4} fill={q.rate! >= s.skill.target ? "#00ff88" : "#fafafa"} stroke="#0a0a0a" strokeWidth={2} />)}
      </svg>
      <figcaption className="mt-1 flex justify-between gap-3 text-sm text-dim"><span className="truncate">{p.title}, {date(p.date.slice(0, 10))}</span><span className="shrink-0"><b className="num text-ink">{pct(p.rate!)}</b> ({p.good} of {p.n})</span></figcaption>
    </figure>
  );
}
