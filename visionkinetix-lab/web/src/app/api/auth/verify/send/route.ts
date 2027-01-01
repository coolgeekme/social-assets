import { mailOn } from "@/lib/config";
import { Fail, limit, route, user } from "@/lib/http";
import { sendLink } from "@/lib/mail";

export const POST = route(async () => {
  const u = await user();
  if (!mailOn()) throw new Fail(409, "This site can't send email yet.", "mail_off");
  if (u.verified) return;
  await limit(`verify-send:${u.id}`, 5, 60);
  await sendLink(u, "verify");
});
