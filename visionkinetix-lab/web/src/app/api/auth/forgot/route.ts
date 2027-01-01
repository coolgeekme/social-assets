import { after } from "next/server";
import { mailOn } from "@/lib/config";
import { one } from "@/lib/db";
import { Fail, body, clientIp, limit, route } from "@/lib/http";
import { sendLink } from "@/lib/mail";
import { Forgot } from "@/lib/schemas";

/** Same answer and same timing whether or not the account exists. */
export const POST = route(async (req) => {
  if (!mailOn()) throw new Fail(409, "This site can't send email yet.", "mail_off");
  const b = await body(req, Forgot);
  await limit(`forgot:${clientIp(req)}`, 20, 60); await limit(`forgot:${b.email}`, 5, 60);
  after(async () => {
    const u = await one<{ id: string; email: string }>("select id, email from users where email = $1", [b.email]);
    if (u) await sendLink(u, "reset").catch((e) => console.error("mail:", e));
  });
});
