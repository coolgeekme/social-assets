import { ShieldCheck } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { type Candidate, ConfirmPlayer } from "@/components/confirm-player";
import { FilmActions } from "@/components/film-actions";
import { FilmStatus } from "@/components/film-status";
import { Progress } from "@/components/progress";
import { Plays } from "@/components/report";
import { Page } from "@/components/shell";
import { MeterKey, SkillRow } from "@/components/skill-row";
import { DemoTag } from "@/components/ui";
import { Uploader } from "@/components/uploader";
import { athletesFor, need } from "@/lib/auth";
import { one, q } from "@/lib/db";
import { SEGMENT, bytes, date } from "@/lib/format";
import { PROVIDER, readLink } from "@/lib/links";
import { film as load, report } from "@/lib/queries";
import { sport } from "@/lib/sports";

export const metadata = { title: "Film report" };

export default async function FilmDetail({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ t?: string }> }) {
  const { user } = await need(), { id } = await params, t = Number((await searchParams).t);
  const f = /^[0-9a-f-]{36}$/.test(id) ? await load(id) : null, a = f && (await athletesFor(user)).find((x) => x.id === f.athlete_id);
  if (!f || !a) notFound();
  const mine = user.role === "parent", r = f.status === "ready" ? await report(f.id) : null, S = sport(a.sport);
  const up = ["awaiting_file", "uploading"].includes(f.status) ? await one<{ name: string; size: string; have: number }>("select u.filename as name, u.size_bytes as size, (select count(*)::int from upload_parts p where p.upload_id = u.id) as have from uploads u where film_id = $1", [f.id]) : null;
  const cand = f.status === "needs_confirmation" ? await q<Candidate>("select sid, t + (select start_s from films where id = $1) as t, seconds, number from candidates where film_id = $1 order by t", [f.id]) : [];
  const cues = [a.jersey_number && `number ${a.jersey_number}`, a.shoe_color && `${a.shoe_color} shoes`, a.sleeve && `${a.sleeve === "both" ? "sleeves on both arms" : `${a.sleeve} arm sleeve`}`, a.wristband && `wristband (${a.wristband})`, a.other_cue].filter(Boolean) as string[];
  const link = f.source === "link" && f.source_url ? readLink(f.source_url) : null, order = { priority: 0, developing: 1, strength: 2, insufficient: 3 };

  return (
    <Page>
      <Link href="/film" className="text-sm font-bold text-dim hover:text-ink">All film</Link>
      <header className="mb-8 mt-2"><h1 className="text-5xl">{f.title}</h1><p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-dim"><span>{date(f.played_on ?? new Date(f.created_at).toISOString())}</span><span>{SEGMENT[f.segment]}</span>{f.provider && <span>{PROVIDER[f.provider]}</span>}{!["queued", "processing"].includes(f.status) && <FilmStatus f={f} />}{f.is_demo && <DemoTag />}</p></header>

      {up !== undefined && ["awaiting_file", "uploading"].includes(f.status) && (
        <div className="space-y-4">
          {link && !("error" in link) && <p className="rounded-sm border border-amber px-4 py-3"><b>The link is saved, but we can&apos;t analyze it yet.</b> {link.note}</p>}
          {mine ? <Uploader filmId={f.id} resume={up && { name: up.name, size: Number(up.size), have: up.have }} /> : <p className="text-dim">Your parent still needs to add the video file.</p>}
        </div>
      )}
      {["queued", "processing"].includes(f.status) && <Progress initial={f} />}
      {f.status === "needs_confirmation" && <ConfirmPlayer filmId={f.id} name={a.name} cues={cues} list={cand} canAnswer={mine} />}
      {f.status === "failed" && <section className="card p-5"><h2 className="text-3xl">This one didn&apos;t work</h2><p className="mt-2">{f.error}</p><p className="mt-2 text-sm text-dim">{f.cleanup ? "Our copy of the film has been deleted." : "We keep our copy for 24 hours so you can try again, then delete it."}</p></section>}

      {r && (
        <div className="space-y-12">
          {r.assessment.withheld ? (
            <section className="card border-amber p-5"><h2 className="text-3xl">Not enough to grade</h2><p className="mt-2 max-w-prose">{r.assessment.coverage.number_reads + r.assessment.coverage.human === 0 ? `We never got a clear look at ${a.name}'s number, so we can't say which player is ${a.name}. Nothing from this film counts toward skills.` : `${a.name} was clearly on film for only ${Math.round(r.assessment.coverage.confirmed_s)} seconds. That's too little to judge anything.`}</p></section>
          ) : (
            <section aria-label="Skills">
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2"><h2 className="text-3xl">What this film shows</h2><MeterKey /></div>
              <ul className="mt-3 divide-y divide-line border-y border-line">{[...r.assessment.skills].sort((x, y) => order[x.level] - order[y.level]).map((s) => <SkillRow key={s.id} label={s.label} r={s} target={s.target} summary={s.summary} />)}</ul>
            </section>
          )}
          {r.assessment.coverage.warnings.length > 0 && <section aria-label="Limits of this film"><h2 className="text-3xl">Limits of this film</h2><ul className="mt-3 max-w-prose list-disc space-y-1.5 pl-5 text-dim">{r.assessment.coverage.warnings.map((w) => <li key={w}>{w}</li>)}</ul></section>}
          <Plays film={f} a={r.assessment} obs={r.observations} skills={S.skills} start={Number.isFinite(t) ? t : null} />
          <section className="flex gap-3 rounded-sm border border-line p-4 text-sm" aria-label="What happened to the film"><ShieldCheck aria-hidden className="size-5 shrink-0 text-green" />
            {f.cleanup ? <p><b>{f.cleanup.verified ? "Film deleted." : "Deletion needs a check."}</b> <span className="text-dim">Removed {f.cleanup.removed.join(" and ") || "temporary files"}, {bytes(f.cleanup.bytes)}, on {new Date(f.cleanup.at).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}.{f.cleanup.original ? ` ${f.cleanup.original}.` : ""} This report and the play times stay.</span></p> : <p className="text-dim">{f.is_demo ? "Made from a computer-generated game. No real person is in it." : "Deleting our copy of the film now."}</p>}
          </section>
        </div>
      )}
      {mine && <div className="mt-10"><FilmActions id={f.id} retry={f.status === "failed"} busy={["queued", "processing"].includes(f.status)} /></div>}
    </Page>
  );
}
