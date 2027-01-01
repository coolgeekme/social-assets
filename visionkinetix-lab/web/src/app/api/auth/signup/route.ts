import { after } from "next/server";
import { startSession } from "@/lib/auth";
import { signupCode } from "@/lib/config";
import { one } from "@/lib/db";
import { Fail, body, clientIp, limit, route } from "@/lib/http";
import { sendLink } from "@/lib/mail";
import { hashPassword, same } from "@/lib/password";
import { Signup } from "@/lib/schemas";

export const POST = route(async (req) => {
  const b = await body(req, Signup), code = signupCode();
  await limit(`signup:${clientIp(req)}`, 20, 60);
  if (code && !same(b.code?.trim() ?? "", code)) throw new Fail(403, "That access code isn't right.", "bad_code");
  const u = await one<{ id: string; email: string }>("insert into users (email, name, role, password_hash) values ($1, $2, 'parent', $3) on conflict (email) do nothing returning id, email", [b.email, b.name, await hashPassword(b.password)]);
  if (!u) throw new Fail(409, "That email already has an account. Sign in instead.", "exists");
  await startSession(u.id);
  after(() => sendLink(u, "verify").catch((e) => console.error("mail:", e)));
});
