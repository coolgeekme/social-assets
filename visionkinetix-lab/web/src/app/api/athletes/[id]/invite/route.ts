import { randomInt } from "node:crypto";
import { one, q } from "@/lib/db";
import { Fail, parent, route } from "@/lib/http";
import { sha256 } from "@/lib/password";

const ABC = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";     // no look-alikes: this gets read out loud

export const POST = route<{ id: string }>(async (_req, { id }) => {
  const u = await parent();
  const a = /^[0-9a-f-]{36}$/.test(id) ? await one<{ user_id: string | null }>("select user_id from athletes where id = $1 and owner_id = $2", [id, u.id]) : null;
  if (!a) throw new Fail(404, "Athlete not found.");
  if (a.user_id) throw new Fail(409, "This athlete already has a login.");
  const code = Array.from({ length: 10 }, () => ABC[randomInt(ABC.length)]).join("");
  await q("delete from invites where athlete_id = $1", [id]);
  await q("insert into invites (code_hash, athlete_id, expires_at) values ($1, $2, now() + interval '3 days')", [sha256(code), id]);
  return { code: `${code.slice(0, 5)}-${code.slice(5)}`, expires_in_days: 3 };
});
