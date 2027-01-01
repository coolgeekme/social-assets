import { startSession } from "@/lib/auth";
import { one } from "@/lib/db";
import { Fail, body, limit, route } from "@/lib/http";
import { hashPassword } from "@/lib/password";
import { Signup } from "@/lib/schemas";

export const POST = route(async (req) => {
  const b = await body(req, Signup);
  await limit(`signup:${req.headers.get("x-forwarded-for")?.split(",")[0] ?? "local"}`, 20, 60);
  const u = await one<{ id: string }>("insert into users (email, name, role, password_hash) values ($1, $2, 'parent', $3) on conflict (email) do nothing returning id", [b.email, b.name, await hashPassword(b.password)]);
  if (!u) throw new Fail(409, "That email already has an account. Sign in instead.", "exists");
  await startSession(u.id);
});
