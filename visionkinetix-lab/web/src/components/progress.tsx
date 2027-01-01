"use client";
import { Check, Loader } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/client";
import type { Film } from "@/lib/queries";
import { eta } from "@/lib/format";

const STEPS = [["fetch", "Copy the film from your link"], ["probe", "Check the video"], ["perceive", "Find players, ball and rim in every frame"], ["identify", "Read jersey numbers and work out which player is yours"], ["events", "Log shots, passes, drives and defense"], ["assess", "Score the evidence"], ["delete", "Delete the film"]] as const;

export function Progress({ initial }: { initial: Film }) {
  const [f, setF] = useState(initial), [seen] = useState<{ t: number; p: number }>(() => ({ t: Date.now(), p: initial.progress ?? 0 })), [now, setNow] = useState<number | null>(null), router = useRouter();
  useEffect(() => {
    const id = setInterval(async () => {
      try {
        const n = await api<Film>(`/api/films/${initial.id}`); setF(n); setNow(Date.now());
        if (!["queued", "processing"].includes(n.status)) { clearInterval(id); router.refresh(); }
      } catch { /* next tick tries again */ }
    }, 2000);
    return () => clearInterval(id);
  }, [initial.id, router]);
  const at = STEPS.findIndex(([k]) => k === f.stage), p = f.progress ?? 0, rate = now ? (p - seen.p) / ((now - seen.t) / 1000) : 0, steps = f.source === "link" && f.provider !== "youtube" && f.provider !== "hudl" ? STEPS : STEPS.slice(1);
  return (
    <section className="card grid-bg p-5 sm:p-8" aria-label="Analysis progress">
      <div className="flex items-end justify-between gap-4">
        <div aria-live="polite"><h2 className="text-3xl">{f.status === "queued" ? "In line" : "Watching the film"}</h2><p className="mt-1 text-sm text-dim">{f.status === "queued" ? (f.error ? `${f.error} Trying again shortly.` : f.ahead ? `${f.ahead} ${f.ahead === 1 ? "film is" : "films are"} ahead of yours. You can close this page.` : "Starts as soon as the analyzer is free.") : f.message}</p></div>
        <span className="num text-4xl font-bold" data-testid="progress">{Math.floor(p * 100)}%</span>
      </div>
      <div role="progressbar" aria-label="Analysis" aria-valuenow={Math.floor(p * 100)} aria-valuemin={0} aria-valuemax={100} className="mt-4 h-1.5 overflow-hidden rounded-full bg-line"><div className="h-full bg-green transition-[width] duration-700" style={{ width: `${p * 100}%` }} /></div>
      {f.status === "processing" && rate > 0 && now! - seen.t > 15000 && <p className="mt-3 text-sm text-dim">About {eta((1 - p) / rate).replace("about ", "")} left. You can close this page.</p>}
      <ol className="mt-6 space-y-2.5">
        {steps.map(([k, l]) => { const i = STEPS.findIndex(([x]) => x === k), done = at > i, on = at === i && f.status === "processing"; return <li key={k} className={`flex items-center gap-3 ${done ? "text-dim" : on ? "font-bold" : "text-faint"}`}>{done ? <Check aria-label="Done" className="size-4 shrink-0 text-green" /> : on ? <Loader aria-label="Working" className="size-4 shrink-0 animate-spin" /> : <span className="grid size-4 shrink-0 place-items-center"><span className="size-1.5 rounded-full bg-line2" /></span>}{l}</li>; })}
      </ol>
      {(f.attempts ?? 0) > 1 && f.status === "processing" && <p className="mt-5 text-sm text-dim">Try {f.attempts} of {f.max_attempts}. It continued from where it stopped.</p>}
    </section>
  );
}
