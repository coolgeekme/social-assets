import { startSession } from "@/lib/auth";
import { tx } from "@/lib/db";
import { Fail, body, limit, route } from "@/lib/http";
import { hashPassword, sha256 } from "@/lib/password";
import { Join } from "@/lib/schemas";

/** The athlete's own login. Only works with a live invite from their parent. */
export const POST = route(async (req) => {
  const b = await body(req, Join);
  await limit(`join:${req.headers.get("x-forwarded-for")?.split(",")[0] ?? "local"}`, 20, 15);
  const hash = await hashPassword(b.password);
  const id = await tx(async (c) => {
    const inv = (await c.query("update invites set used_at = now() where code_hash = $1 and used_at is null and expires_at > now() returning athlete_id", [sha256(b.code.toUpperCase().replace(/[^A-Z0-9]/g, ""))])).rows[0];
    if (!inv) throw new Fail(404, "That code is wrong, used or expired. Ask your parent for a new one.", "bad_code");
    const u = (await c.query("insert into users (email, name, role, password_hash) values ($1, $2, 'athlete', $3) on conflict (email) do nothing returning id", [b.email, b.name, hash])).rows[0];
    if (!u) throw new Fail(409, "That email already has an account.", "exists");
    await c.query("update athletes set user_id = $1 where id = $2", [u.id, inv.athlete_id]);
    return u.id as string;
  });
  await startSession(id);
});
