import { q } from "@/lib/db";
import { Fail, athlete, body, route } from "@/lib/http";
import { Goal } from "@/lib/schemas";
import { sport } from "@/lib/sports";

export const POST = route(async (req) => {
  const { a } = await athlete(), b = await body(req, Goal), d = sport(a.sport).drills.find((x) => x.id === b.drill_id);
  if (!d) throw new Fail(404, "Drill not found.");
  await q(`insert into goals (athlete_id, drill_id, per_week, goal, lower_better) values ($1,$2,$3,$4,$5)
           on conflict (athlete_id, drill_id) do update set per_week = excluded.per_week, goal = excluded.goal, reached_at = null`, [a.id, d.id, b.per_week, b.goal, !!d.measure.lower]);
});
