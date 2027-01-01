import { NextResponse } from "next/server";
import { ZodError, type ZodType } from "zod";
import { type Athlete, type User, currentAthlete, currentUser } from "./auth";
import { mailOn } from "./config";
import { one, q } from "./db";

export class Fail extends Error {
  constructor(public status: number, message: string, public code = "error") { super(message); }
}

type Ctx<P> = { params: Promise<P> };

/** Some hosts rewrite the Host header, so the address in APP_URL also counts as us. */
const sameSite = (origin: string) => { try { return new URL(process.env.APP_URL ?? "").origin === origin; } catch { return false; } };

/** Uniform errors plus a same-origin check on anything that changes state. */
export function route<P = Record<string, never>>(fn: (req: Request, params: P) => Promise<unknown>) {
  return async (req: Request, ctx: Ctx<P>) => {
    try {
      if (req.method !== "GET" && req.method !== "HEAD") {
        const origin = req.headers.get("origin"), host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
        if (!origin || (new URL(origin).host !== host && !sameSite(origin))) throw new Fail(403, "This request came from another site.", "bad_origin");
      }
      const r = await fn(req, await ctx.params);
      return r instanceof Response ? r : NextResponse.json(r ?? { ok: true });
    } catch (e) {
      if (e instanceof Fail) return NextResponse.json({ error: e.message, code: e.code }, { status: e.status });
      if (e instanceof ZodError) return NextResponse.json({ error: e.issues[0]?.message ?? "Check the form and try again.", code: "invalid", field: e.issues[0]?.path.join(".") }, { status: 400 });
      console.error(e);
      return NextResponse.json({ error: "Something broke on our side. Try again.", code: "server" }, { status: 500 });
    }
  };
}

export async function body<T>(req: Request, schema: ZodType<T>): Promise<T> {
  let j: unknown;
  try { j = await req.json(); } catch { throw new Fail(400, "Send JSON."); }
  return schema.parse(j);
}

export async function user(): Promise<User> {
  const u = await currentUser();
  if (!u) throw new Fail(401, "Sign in first.", "signed_out");
  return u;
}

export async function parent(): Promise<User> {
  const u = await user();
  if (u.role !== "parent") throw new Fail(403, "Only the parent account can do this.", "parent_only");
  return u;
}

/** Sending film needs a parent whose email is real, when this site can check that. */
export async function confirmed(): Promise<User> {
  const u = await parent();
  if (mailOn() && !u.verified) throw new Fail(403, `Confirm your email first. The link went to ${u.email}.`, "unverified");
  return u;
}

export async function athlete(): Promise<{ u: User; a: Athlete }> {
  const u = await user(), a = await currentAthlete();
  if (!a) throw new Fail(409, "Add an athlete first.", "no_athlete");
  return { u, a };
}

/** Loads a film only if this user may see it. Same answer for "missing" and "not yours". */
export async function filmFor<T extends Record<string, unknown> = Record<string, unknown>>(id: string): Promise<{ u: User; film: T & { id: string; athlete_id: string; status: string } }> {
  const u = await user();
  if (!/^[0-9a-f-]{36}$/.test(id)) throw new Fail(404, "Film not found.");
  const film = await one<T & { id: string; athlete_id: string; status: string }>("select f.* from films f join athletes a on a.id = f.athlete_id where f.id = $1 and (a.owner_id = $2 or a.user_id = $2)", [id, u.id]);
  if (!film) throw new Fail(404, "Film not found.");
  return { u, film };
}

/**
 * The visitor's address. Anyone can write their own x-forwarded-for, and each proxy adds the real one at the end, so count from
 * the right: TRUST_PROXY_HOPS is how many proxies sit in front of this app (1 on most hosts, 2 behind Cloudflare plus a host).
 */
export function clientIp(req: Request): string {
  const xs = (req.headers.get("x-forwarded-for") ?? "").split(",").map((s) => s.trim()).filter(Boolean), ip = xs.at(-Number(process.env.TRUST_PROXY_HOPS || 1)) ?? xs[0] ?? "local";
  return /^[0-9a-f:]+$/i.test(ip) && ip.includes("::") === false && ip.includes(":") ? ip.split(":").slice(0, 4).join(":") : ip;   // one IPv6 home is a whole /64
}

export async function limit(key: string, max: number, minutes: number): Promise<void> {
  await q("delete from rate_hits where at < now() - interval '1 day'");
  const r = await one<{ n: number }>("select count(*)::int as n from rate_hits where key = $1 and at > now() - make_interval(mins => $2)", [key, minutes]);
  if ((r?.n ?? 0) >= max) throw new Fail(429, `Too many tries. Wait ${minutes >= 120 ? `${Math.round(minutes / 60)} hours` : `${minutes} minutes`}.`, "rate_limited");
  await q("insert into rate_hits (key) values ($1)", [key]);
}
