"use client";
import { Check } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import { clock } from "@/lib/format";
import { Problem } from "./form";

export type Candidate = { sid: number; t: number; seconds: number; number: string | null };

export function ConfirmPlayer({ filmId, name, cues, list, canAnswer }: { filmId: string; name: string; cues: string[]; list: Candidate[]; canAnswer: boolean }) {
  const [yes, setYes] = useState<number[]>([]), [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), router = useRouter();
  const go = async (none: boolean) => { setBusy(true); setErr(null); try { await api(`/api/films/${filmId}/confirm`, "POST", { yes: none ? [] : yes, none }); router.refresh(); } catch (e) { setErr((e as Error).message); setBusy(false); } };
  return (
    <section aria-label="Point out the athlete">
      <h2 className="text-4xl">Which ones are {name}?</h2>
      <p className="mt-2 max-w-prose text-dim">We couldn&apos;t read the jersey clearly enough to be sure, and we won&apos;t guess. Tap every photo that shows {name}. You only do this once per film.</p>
      {cues.length > 0 && <p className="mt-2 text-sm"><b>Look for:</b> {cues.join(", ")}</p>}
      <ul className="mt-5 grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-5">
        {list.map((c) => { const on = yes.includes(c.sid); return (
          <li key={c.sid}><button disabled={!canAnswer || busy} aria-pressed={on} aria-label={`Player at ${clock(c.t)}${c.number ? `, number looks like ${c.number}` : ""}`} onClick={() => setYes((y) => (on ? y.filter((x) => x !== c.sid) : [...y, c.sid]))} className={`relative block aspect-[1/2] w-full overflow-hidden rounded-sm border-2 bg-card ${on ? "border-green" : "border-line hover:border-line2"}`}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/api/films/${filmId}/candidates/${c.sid}`} alt="" className="size-full object-contain" />
            <span className="num absolute bottom-0 left-0 bg-bg px-1.5 py-0.5 text-xs">{clock(c.t)}</span>
            {on && <span className="absolute right-1 top-1 grid size-6 place-items-center rounded-full bg-green text-bg"><Check aria-hidden className="size-4" strokeWidth={3} /></span>}
          </button></li>); })}
      </ul>
      <div className="mt-5 space-y-3"><Problem>{err}</Problem>
        {canAnswer ? <div className="flex flex-wrap gap-3"><button className="btn-red" disabled={busy || !yes.length} onClick={() => void go(false)}>{yes.length ? `That's ${name} (${yes.length})` : "Tap a photo"}</button><button className="btn-line" disabled={busy} onClick={() => void go(true)}>Not in any of these</button></div>
          : <p className="text-sm text-dim">Your parent needs to answer this from their account.</p>}
      </div>
      <p className="mt-4 text-sm text-dim">These photos are deleted with the film when the report is done.</p>
    </section>
  );
}
