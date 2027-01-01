"use client";
import { useState } from "react";
import { api } from "@/lib/client";
import { COLORS, SPORTS } from "@/lib/sports";
import { Field, Problem, useSubmit } from "./form";

export type AthleteValues = { id?: string; name: string; sport: string; position: string; level: string; jersey_number: string | null; shoe_color: string | null; sleeve: string | null; wristband: string | null; other_cue: string | null };
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
const Opts = ({ of, none }: { of: readonly string[]; none?: string }) => <>{none !== undefined && <option value="">{none}</option>}{of.map((o) => <option key={o} value={o}>{cap(o)}</option>)}</>;

export function AthleteForm({ initial }: { initial?: AthleteValues }) {
  const [sportId, setSport] = useState(initial?.sport ?? "basketball"), sport = SPORTS[sportId], [saved, setSaved] = useState(false);
  const { busy, error, onSubmit } = useSubmit(async (f) => {
    const v = (k: string) => String(f.get(k) ?? "").trim() || null;
    const b = { name: v("name") ?? "", sport: sportId, position: v("position") ?? "", level: v("level") ?? "", jersey_number: v("jersey_number"), shoe_color: v("shoe_color"), sleeve: v("sleeve"), wristband: v("wristband"), other_cue: v("other_cue") ?? undefined };
    if (initial?.id) { await api(`/api/athletes/${initial.id}`, "PATCH", b); setSaved(true); return; }
    await api("/api/athletes", "POST", { ...b, consent: f.get("consent") === "on" }); return "/film/new";
  });
  return (
    <form onSubmit={onSubmit} onChange={() => setSaved(false)} className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Athlete's first name"><input className="field" name="name" defaultValue={initial?.name} maxLength={60} required /></Field>
        <Field label="Sport" hint={sport.analysis === "available" ? undefined : "You can set up a profile now. Film analysis for this sport isn't built yet."}>
          <select className="field" name="sport" value={sportId} onChange={(e) => setSport(e.target.value)}>{Object.values(SPORTS).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
        </Field>
        <Field label="Position"><select className="field" name="position" defaultValue={initial?.position} key={sportId + "p"}><Opts of={sport.positions} /></select></Field>
        <Field label="Level"><select className="field" name="level" defaultValue={initial?.level} key={sportId + "l"}><Opts of={sport.levels} /></select></Field>
      </div>
      <fieldset className="space-y-4">
        <legend className="mb-1 font-head text-2xl font-extrabold uppercase">How we&apos;ll spot them</legend>
        <p className="text-sm text-dim">The jersey number matters most. Everything else helps when the number is hidden.</p>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Jersey number"><input className="field num" name="jersey_number" inputMode="numeric" pattern="\d{0,2}" maxLength={2} defaultValue={initial?.jersey_number ?? ""} placeholder="0 to 99" /></Field>
          <Field label="Shoe color"><select className="field" name="shoe_color" defaultValue={initial?.shoe_color ?? ""}><Opts of={COLORS} none="Skip" /></select></Field>
          <Field label="Arm sleeve"><select className="field" name="sleeve" defaultValue={initial?.sleeve ?? ""}><Opts of={["left", "right", "both"]} none="None" /></select></Field>
          <Field label="Wristband"><select className="field" name="wristband" defaultValue={initial?.wristband ?? ""}><Opts of={["left", "right", "both"]} none="None" /></select></Field>
        </div>
        <Field label="Anything else?" hint="Shown to you if we ever need you to point them out."><input className="field" name="other_cue" maxLength={120} defaultValue={initial?.other_cue ?? ""} placeholder="White headband, knee pads" /></Field>
      </fieldset>
      {!initial && (
        <label className="flex gap-3 rounded-sm border border-line2 p-4 text-sm">
          <input type="checkbox" name="consent" required className="mt-0.5 size-5 shrink-0 accent-red" />
          <span><b>I&apos;m this athlete&apos;s parent or guardian</b> and agree to their game film being analyzed here. Film is deleted after analysis. I can delete everything in Settings.</span>
        </label>
      )}
      <Problem>{error}</Problem>
      <div className="flex items-center gap-4"><button className="btn-red" disabled={busy}>{busy ? "Saving" : initial ? "Save changes" : "Save and add film"}</button>{saved && <span role="status" className="text-sm font-bold text-green">Saved</span>}</div>
    </form>
  );
}
