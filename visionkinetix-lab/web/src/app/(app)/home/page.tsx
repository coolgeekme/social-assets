import Link from "next/link";
import { FilmStatus } from "@/components/film-status";
import { Page } from "@/components/shell";
import { Trend } from "@/components/trend";
import { DemoTag, Empty, LevelTag, PageHead } from "@/components/ui";
import { need } from "@/lib/auth";
import { one, q } from "@/lib/db";
import { reason } from "@/lib/feed";
import { clock } from "@/lib/format";
import { films, skillStates } from "@/lib/queries";

export const metadata = { title: "Progress" };
export default async function Home() {
  const { user, athlete } = await need();
  const [{ states, games }, F, wk, mins, goals] = await Promise.all([
    skillStates(athlete), films(athlete.id),
    one<{ n: number; days: number }>("select count(*)::int as n, count(distinct at::date)::int as days from drill_logs where athlete_id = $1 and at > now() - interval '7 days'", [athlete.id]),
    one<{ s: number }>("select coalesce(sum((coverage->>'confirmed_s')::real), 0)::real as s from assessments where athlete_id = $1", [athlete.id]),
    q<{ open: number; hit: number }>("select count(*) filter (where reached_at is null)::int as open, count(*) filter (where reached_at is not null)::int as hit from goals where athlete_id = $1", [athlete.id]),
  ]);
  const top = states.find((s) => s.level === "priority" && s.rate! - s.skill.target === Math.min(...states.filter((x) => x.level === "priority").map((x) => x.rate! - x.skill.target))), good = states.filter((s) => s.level === "strength"), even = states.filter((s) => s.level === "developing"), moved = states.filter((s) => s.history.filter((h) => h.rate !== null).length > 1), open = F.find((f) => !["ready", "canceled"].includes(f.status));
  if (!F.length) return <Page><PageHead title={`${athlete.name}’s progress`} /><Empty title="Starts with one game" action={user.role === "parent" ? <Link href="/film/new" className="btn-red">Add film</Link> : undefined}>After the first film you&apos;ll see what to work on. After the second you&apos;ll see whether it&apos;s changing.</Empty></Page>;
  return (
    <Page wide>
      <PageHead title={`${athlete.name}’s progress`}>{athlete.is_demo ? <DemoTag text="Demo data from synthetic games" /> : undefined}</PageHead>
      {open && <Link href={`/film/${open.id}`} className="mb-8 flex min-h-14 items-center justify-between gap-4 rounded-sm border border-line2 px-4 hover:bg-card"><b className="truncate">{open.title}</b><FilmStatus f={open} /></Link>}
      <section className="grid-bg card p-6 sm:p-8" aria-label="Main focus">
        {top ? <><LevelTag level="priority" /><h2 className="mt-2 text-5xl sm:text-6xl">{top.skill.label}</h2><p className="mt-3 max-w-prose">{reason(top)}</p><div className="mt-5 flex flex-wrap gap-3"><Link href="/feed" className="btn-red">Open training feed</Link><Link href="/skills" className="btn-line">See the plays</Link></div></>
          : <><h2 className="text-4xl sm:text-5xl">{good.length || even.length ? "No clear weak spot yet" : "Still gathering evidence"}</h2><p className="mt-3 max-w-prose text-dim">{good.length || even.length ? [good.length ? `Strong so far: ${good.map((s) => s.skill.label.toLowerCase()).join(", ")}.` : "", even.length ? `On track: ${even.map((s) => s.skill.label.toLowerCase()).join(", ")}.` : "", states.some((s) => s.level === "insufficient") ? "The other skills need more film." : ""].filter(Boolean).join(" ") : "We haven't seen enough plays to name a priority. Another game will help more than anything."}</p></>}
      </section>
      <dl className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[["Films analyzed", String(games.length)], ["Time confirmed on film", clock(mins?.s ?? 0)], ["Drill results this week", String(wk?.n ?? 0)], ["Goals reached", `${goals[0].hit} of ${goals[0].hit + goals[0].open}`]].map(([l, v]) => <div key={l} className="card flex flex-col-reverse justify-end p-4"><dt className="text-sm text-dim">{l}</dt><dd className="num text-3xl font-bold">{v}</dd></div>)}
      </dl>
      <section className="mt-12" aria-label="Change by game">
        <h2 className="text-3xl">Change by game</h2>
        {moved.length ? <><p className="mt-1 text-sm text-dim">Each dot is one film. The line across is the goal. Green dots met it. One game is a small sample, so look for a direction over several.</p><div className="mt-5 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">{moved.map((s) => <div key={s.skill.id}><div className="flex items-baseline justify-between gap-3"><h3 className="text-xl">{s.skill.label}</h3><LevelTag level={s.level} /></div><Trend s={s} /></div>)}</div></>
          : <p className="mt-2 text-dim">Needs two films with at least three plays of the same skill. {games.length < 2 && "Add another game to start the comparison."}</p>}
      </section>
    </Page>
  );
}
