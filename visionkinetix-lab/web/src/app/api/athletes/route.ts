import { selectAthlete } from "@/lib/auth";
import { one } from "@/lib/db";
import { body, limit, parent, route } from "@/lib/http";
import { CONSENT_VERSION, NewAthlete } from "@/lib/schemas";

export const POST = route(async (req) => {
  const u = await parent(), b = await body(req, NewAthlete);
  await limit(`athlete:${u.id}`, 10, 1440);
  const a = await one<{ id: string }>(
    `insert into athletes (owner_id, name, sport, position, level, jersey_number, shoe_color, sleeve, wristband, other_cue, consent_at, consent_version)
     values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10, now(), $11) returning id`,
    [u.id, b.name, b.sport, b.position, b.level, b.jersey_number, b.shoe_color, b.sleeve, b.wristband, b.other_cue, CONSENT_VERSION]);
  await selectAthlete(a!.id);
  return { id: a!.id };
});
