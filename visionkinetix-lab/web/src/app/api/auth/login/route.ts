import { startSession } from "@/lib/auth";
import { one } from "@/lib/db";
import { Fail, body, limit, route } from "@/lib/http";
import { DUMMY_HASH, checkPassword } from "@/lib/password";
import { Login } from "@/lib/schemas";

export const POST = route(async (req) => {
  const b = await body(req, Login);
  await limit(`login:${b.email}`, 10, 15);
  const u = await one<{ id: string; password_hash: string }>("select id, password_hash from users where email = $1", [b.email]);
  if (!(await checkPassword(b.password, u?.password_hash ?? DUMMY_HASH)) || !u) throw new Fail(401, "Email or password is wrong.", "bad_login");
  await startSession(u.id);
});
