import { tx } from "@/lib/db";
import { Fail, body, clientIp, limit, route } from "@/lib/http";
import { sha256 } from "@/lib/password";
import { Verify } from "@/lib/schemas";

/** A button press, not a page load: mail scanners open links, and that must not use them up. */
export const POST = route(async (req) => {
  const b = await body(req, Verify);
  await limit(`verify:${clientIp(req)}`, 30, 60);
  await tx(async (c) => {
    const t = (await c.query("delete from email_tokens where token_hash = $1 and kind = 'verify' and expires_at > now() returning user_id", [sha256(b.token)])).rows[0];
    if (!t) throw new Fail(404, "That link is used or expired. Sign in and ask for a new one.", "bad_link");
    await c.query("update users set email_verified_at = now() where id = $1", [t.user_id]);
  });
});
