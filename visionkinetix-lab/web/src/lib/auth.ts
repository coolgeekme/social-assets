import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { one, q } from "./db";
import { sha256, token } from "./password";

const COOKIE = "vk_session", ATHLETE = "vk_athlete", DAYS = 30;
const secure = () => (process.env.APP_URL ?? "").startsWith("https://");

export type User = { id: string; email: string; name: string; role: "parent" | "athlete"; verified: boolean };
export type Athlete = {
  id: string; owner_id: string; user_id: string | null; name: string; sport: string; position: string; level: string;
  jersey_number: string | null; shoe_color: string | null; sleeve: string | null; wristband: string | null; other_cue: string | null; is_demo: boolean;
};

export async function startSession(userId: string): Promise<void> {
  const t = token(), expires = new Date(Date.now() + DAYS * 864e5);
  await q("insert into sessions (token_hash, user_id, expires_at) values ($1, $2, $3)", [sha256(t), userId, expires]);
  await q("delete from sessions where expires_at < now()");
  (await cookies()).set(COOKIE, t, { httpOnly: true, sameSite: "lax", secure: secure(), path: "/", expires });
}

export async function endSession(): Promise<void> {
  const c = await cookies(), t = c.get(COOKIE)?.value;
  if (t) await q("delete from sessions where token_hash = $1", [sha256(t)]);
  c.delete(COOKIE); c.delete(ATHLETE);
}

export const currentUser = cache(async (): Promise<User | null> => {
  const t = (await cookies()).get(COOKIE)?.value;
  if (!t) return null;
  return one<User>("select u.id, u.email, u.name, u.role, u.email_verified_at is not null as verified from sessions s join users u on u.id = s.user_id where s.token_hash = $1 and s.expires_at > now()", [sha256(t)]);
});

/** Every athlete this user may see: their own children, or themselves. */
export async function athletesFor(u: User): Promise<Athlete[]> {
  return q<Athlete>("select * from athletes where owner_id = $1 or user_id = $1 order by created_at", [u.id]);
}

export const currentAthlete = cache(async (): Promise<Athlete | null> => {
  const u = await currentUser();
  if (!u) return null;
  const all = await athletesFor(u), want = (await cookies()).get(ATHLETE)?.value;
  return all.find((a) => a.id === want) ?? all[0] ?? null;
});

export async function selectAthlete(id: string): Promise<void> {
  (await cookies()).set(ATHLETE, id, { httpOnly: true, sameSite: "lax", secure: secure(), path: "/", maxAge: 365 * 86400 });
}

/** For pages: signed in and has an athlete, or go where that can be fixed. */
export async function need(): Promise<{ user: User; athlete: Athlete }> {
  const user = await currentUser();
  if (!user) redirect("/login");
  const athlete = await currentAthlete();
  if (!athlete) redirect(user.role === "parent" ? "/onboarding" : "/join");
  return { user, athlete };
}
