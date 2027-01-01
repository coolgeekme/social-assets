import { createTransport } from "nodemailer";
import { mailOn } from "./config";
import { q } from "./db";
import { sha256, token } from "./password";

/** Any SMTP service works. Off until SMTP_URL and MAIL_FROM are set. */
async function send(to: string, subject: string, text: string): Promise<void> {
  const t = createTransport(process.env.SMTP_URL!, { from: process.env.MAIL_FROM! });
  try { await t.sendMail({ to, subject, text }); } finally { t.close(); }
}

const LINKS = {
  verify: { hours: 48, path: "/verify", subject: "Confirm your email", text: (l: string) => `Confirm this email to start adding film to VisionKinetix Lab:\n\n${l}\n\nThe link works for 2 days. If you didn't sign up, ignore this.` },
  reset: { hours: 1, path: "/reset", subject: "Set a new password", text: (l: string) => `Set a new password for VisionKinetix Lab:\n\n${l}\n\nThe link works for 1 hour. If you didn't ask for it, ignore this. Your password hasn't changed.` },
};

/** Emails a single-use link. The address comes from APP_URL, never from the request, so nobody can point it at their own site. */
export async function sendLink(u: { id: string; email: string }, kind: keyof typeof LINKS): Promise<void> {
  if (!mailOn()) return;
  const t = token(), k = LINKS[kind];
  await q("delete from email_tokens where (user_id = $1 and kind = $2) or expires_at < now()", [u.id, kind]);
  await q("insert into email_tokens (token_hash, user_id, kind, expires_at) values ($1, $2, $3, now() + make_interval(hours => $4))", [sha256(t), u.id, kind, k.hours]);
  await send(u.email, k.subject, k.text(`${process.env.APP_URL!.replace(/\/$/, "")}${k.path}?token=${t}`));
}
