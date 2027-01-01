import Link from "next/link";
import { Page } from "@/components/shell";
import { MeterKey, SkillRow } from "@/components/skill-row";
import { Trend } from "@/components/trend";
import { DemoTag, Empty, PageHead } from "@/components/ui";
import { need } from "@/lib/auth";
import { clock } from "@/lib/format";
import { evidence, skillStates } from "@/lib/queries";

export const metadata = { title: "Skills" };
export default async function Skills() {
  const { athlete } = await need(), [{ states, games }, ev] = await Promise.all([skillStates(athlete), evidence(athlete.id)]), rank = { priority: 0, developing: 1, strength: 2, insufficient: 3 };
  const n = games.filter((g) => !g.withheld).length;
  return (
    <Page>
      <PageHead title="Skills">{n ? <>From {n} {n === 1 ? "film" : "films"}. Recent games count more. {athlete.is_demo && <DemoTag text="Demo data" />}</> : undefined}</PageHead>
      {!n ? <Empty title={games.length ? "Not enough film to grade" : "Nothing measured yet"} action={<Link href="/film" className="btn-red">Go to film</Link>}>{games.length ? `${games.length === 1 ? "The film" : "The films"} so far didn’t show ${athlete.name} clearly for long enough. A longer recording where the jersey number is readable will fix that.` : "Skills fill in once a film is analyzed. We only grade what we can see, so some may stay blank."}</Empty> : (
        <><MeterKey /><ul className="mt-3 divide-y divide-line border-y border-line">
          {[...states].sort((a, b) => rank[a.level] - rank[b.level]).map((s) => {
            const E = ev.filter((e) => e.skill === s.skill.id), tot = s.good + s.bad;
            return (
              <SkillRow key={s.skill.id} label={s.skill.label} r={s} target={s.skill.target} blind={s.skill.blind} summary={s.level === "insufficient" ? `Not enough yet: ${tot} of the ${s.skill.min} ${s.skill.unit} it takes to say anything.` : `${s.good} of ${tot} ${s.skill.unit} ${s.skill.good}${s.trend === null ? "" : Math.abs(s.trend) < 0.05 ? ". About the same as before" : s.trend > 0 ? `. Up ${Math.round(s.trend * 100)} points from earlier games` : `. Down ${Math.round(-s.trend * 100)} points from earlier games`}.`}>
                <Trend s={s} />
                {E.length > 0 && <details className="mt-1"><summary className="inline-flex min-h-11 items-center text-sm font-bold underline">See the plays</summary><ul className="mb-2 divide-y divide-line border-y border-line text-sm">{E.slice(0, 12).map((e) => <li key={e.film_id + e.t0 + e.note}><Link className="flex min-h-11 items-center gap-3 hover:bg-card" href={`/film/${e.film_id}?t=${e.t0.toFixed(1)}`}><span className="num w-12 font-bold">{clock(e.t0)}</span><span className={e.polarity > 0 ? "text-green" : "text-amber"}>{e.polarity > 0 ? "Good" : "Work on it"}</span><span className="min-w-0 flex-1 truncate text-dim">{e.note}, {e.film}</span></Link></li>)}</ul></details>}
              </SkillRow>);
          })}
        </ul></>
      )}
    </Page>
  );
}
