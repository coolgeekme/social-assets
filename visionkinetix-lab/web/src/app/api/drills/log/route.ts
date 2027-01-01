import { one, q } from "@/lib/db";
import { Fail, athlete, body, route } from "@/lib/http";
import { DrillLog } from "@/lib/schemas";
import { sport } from "@/lib/sports";

export const POST = route(async (req) => {
  const { a } = await athlete(), b = await body(req, DrillLog), d = sport(a.sport).drills.find((x) => x.id === b.drill_id);
  if (!d) throw new Fail(404, "Drill not found.");
  if (d.measure.of && b.value > d.measure.of) throw new Fail(400, `This drill is out of ${d.measure.of}.`);
  await q("insert into drill_logs (athlete_id, drill_id, value) values ($1,$2,$3)", [a.id, d.id, b.value]);
  await q("insert into feed_events (athlete_id, item_key, action) values ($1,$2,'done')", [a.id, `drill:${d.id}`]);
  await q("update goals set baseline = coalesce(baseline, $3) where athlete_id = $1 and drill_id = $2", [a.id, d.id, b.value]);
  const g = await one<{ reached: boolean }>(
    "update goals set reached_at = coalesce(reached_at, now()) where athlete_id = $1 and drill_id = $2 and case when lower_better then $3::real <= goal else $3::real >= goal end returning true as reached", [a.id, d.id, b.value]);
  return { reached: !!g };
});
