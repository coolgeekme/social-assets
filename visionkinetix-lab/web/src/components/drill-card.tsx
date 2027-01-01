"use client";
import { Check, Target } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import type { Drill } from "@/lib/sports";
import { Problem } from "./form";

export type GoalRow = { drill_id: string; per_week: number; goal: number; baseline: number | null; reached_at: string | null };
export type LogRow = { drill_id: string; value: number; at: string };

export function DrillCard({ d, skill, why, goal, logs, week }: { d: Drill; skill: string; why: string; goal: GoalRow | null; logs: LogRow[]; week: number }) {
  const [v, setV] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), [hit, setHit] = useState(false), router = useRouter(), m = d.measure, best = logs.length ? (m.lower ? Math.min : Math.max)(...logs.map((l) => l.value)) : null;
  const act = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(null); try { await fn(); router.refresh(); } catch (e) { setErr((e as Error).message); } setBusy(false); };
  const g = goal?.goal ?? m.goal, base = goal?.baseline ?? null, done = base !== null && best !== null && base !== g ? Math.max(0, Math.min(1, (best - base) / (g - base))) : best !== null && (m.lower ? best <= g : best >= g) ? 1 : 0;
  return (
    <article id={d.id} className="card scroll-mt-6 p-5 target:border-red">
      <div className="flex items-baseline justify-between gap-3"><span className="font-head text-lg font-extrabold uppercase text-red">{skill}</span><span className="text-sm text-dim">{d.minutes} min</span></div>
      <h3 className="mt-1 text-3xl">{d.title}</h3>
      <p className="mt-2 text-sm"><b>Why this:</b> {why}</p>
      <details className="mt-1"><summary className="inline-flex min-h-11 items-center text-sm font-bold underline">How to do it</summary><ol className="space-y-2 pb-2 text-sm">{d.steps.map((s, i) => <li key={s} className="flex gap-3"><span className="num w-4 shrink-0 font-bold text-red">{i + 1}</span>{s}</li>)}</ol><p className="pb-2 text-sm text-dim">You need: {d.equipment.toLowerCase()}.</p></details>
      <div className="mt-2 border-t border-line pt-4">
        <p className="text-sm text-dim">{m.label}</p>
        {goal ? (
          <>
            <div className="mt-1 flex items-baseline justify-between gap-3"><span><b className="num text-2xl">{best ?? "--"}</b><span className="text-dim"> best, goal <span className="num">{g}</span></span></span><span className={`text-sm font-bold ${week >= goal.per_week ? "text-green" : "text-dim"}`}>{week} of {goal.per_week} this week</span></div>
            <div role="progressbar" aria-label="Progress to goal" aria-valuenow={Math.round(done * 100)} aria-valuemin={0} aria-valuemax={100} className="mt-2 h-1.5 rounded-full bg-line"><div className="h-full rounded-full bg-green" style={{ width: `${done * 100}%` }} /></div>
            {goal.reached_at || hit ? <p role="status" className="mt-3 flex items-center gap-2 text-sm font-bold text-green"><Check aria-hidden className="size-4" />Goal reached</p> : null}
            <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); void act(async () => { const r = await api<{ reached: boolean }>("/api/drills/log", "POST", { drill_id: d.id, value: Number(v) }); setHit(r.reached); setV(""); }); }}>
              <input className="field num" aria-label={`Today's result: ${m.label}`} type="number" inputMode="decimal" step="any" min={0} max={m.of} required value={v} onChange={(e) => setV(e.target.value)} placeholder={base === null ? "First result" : "Today's result"} /><button className="btn-red shrink-0" disabled={busy}>Log it</button>
            </form>
          </>
        ) : (
          <div className="mt-2 flex items-center justify-between gap-3"><p>Goal: <b className="num">{g}</b>{m.of ? ` of ${m.of}` : ` ${m.unit}`}, {d.per_week} times a week</p><button className="btn-red shrink-0 whitespace-nowrap" disabled={busy} onClick={() => void act(() => api("/api/goals", "POST", { drill_id: d.id, per_week: d.per_week, goal: g }))}><Target aria-hidden className="size-4" />Add to my plan</button></div>
        )}
        <div className="mt-2"><Problem>{err}</Problem></div>
      </div>
    </article>
  );
}
