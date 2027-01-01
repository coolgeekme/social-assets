import { DrillCard, type GoalRow, type LogRow } from "@/components/drill-card";
import { Page } from "@/components/shell";
import { Empty, PageHead } from "@/components/ui";
import { need } from "@/lib/auth";
import { q } from "@/lib/db";
import { need as weight, reason } from "@/lib/feed";
import { skillStates } from "@/lib/queries";
import { sport } from "@/lib/sports";

export const metadata = { title: "Drills" };
export default async function Drills() {
  const { athlete } = await need(), S = sport(athlete.sport), [{ states }, goals, logs] = await Promise.all([skillStates(athlete), q<GoalRow>("select drill_id, per_week, goal, baseline, reached_at::text from goals where athlete_id = $1", [athlete.id]), q<LogRow>("select drill_id, value, at::text from drill_logs where athlete_id = $1 order by at", [athlete.id])]);
  if (!S.drills.length) return <Page><Empty title="No drills yet">Drills for {S.name.toLowerCase()} aren&apos;t written yet.</Empty></Page>;
  const week = Date.now() - 7 * 864e5, by = [...states].sort((a, b) => weight(b) - weight(a)), G = new Map(goals.map((g) => [g.drill_id, g]));
  const all = by.flatMap((s) => S.drills.filter((d) => d.skill === s.skill.id).map((d) => ({ d, s }))), plan = all.filter((x) => G.has(x.d.id)), rest = all.filter((x) => !G.has(x.d.id));
  const pick = rest.filter((x) => x.s.level === "priority" || x.s.level === "developing").slice(0, 4), more = rest.filter((x) => !pick.includes(x));
  const card = ({ d, s }: (typeof all)[number]) => <DrillCard key={d.id} d={d} skill={s.skill.label} why={reason(s)} goal={G.get(d.id) ?? null} logs={logs.filter((l) => l.drill_id === d.id)} week={logs.filter((l) => l.drill_id === d.id && Date.parse(l.at) > week).length} />;
  const sect = (t: string, L: typeof all) => L.length > 0 && <section className="mb-12" aria-label={t}><h2 className="mb-4 text-3xl">{t}</h2><div className="grid items-start gap-4 lg:grid-cols-2">{L.map(card)}</div></section>;
  return <Page wide><PageHead title="Drills">Two or three drills done every week beats ten done once.</PageHead>{sect("My plan", plan)}{sect("Picked from your film", pick)}{sect(pick.length || plan.length ? "Everything else" : "Start with any of these", more)}</Page>;
}
