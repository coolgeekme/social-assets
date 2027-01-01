import { startSession } from "@/lib/auth";
import { tx } from "@/lib/db";
import { Fail, body, clientIp, limit, route } from "@/lib/http";
import { hashPassword, sha256 } from "@/lib/password";
import { Reset } from "@/lib/schemas";

/** Sets a new password and signs out everywhere else. */
export const POST = route(async (req) => {
  const b = await body(req, Reset);
  await limit(`reset:${clientIp(req)}`, 20, 60);
  const hash = await hashPassword(b.password);
  const id = await tx(async (c) => {
    const t = (await c.query("delete from email_tokens where token_hash = $1 and kind = 'reset' and expires_at > now() returning user_id", [sha256(b.token)])).rows[0];
    if (!t) throw new Fail(404, "That link is used or expired. Ask for a new one.", "bad_link");
    await c.query("update users set password_hash = $2, email_verified_at = coalesce(email_verified_at, now()) where id = $1", [t.user_id, hash]);
    await c.query("delete from sessions where user_id = $1", [t.user_id]);
    return t.user_id as string;
  });
  await startSession(id);
});
