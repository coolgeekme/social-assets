import { timingSafeEqual } from "node:crypto";
import { refresh, verify } from "@/lib/content";
import { pool } from "@/lib/db";
import { Fail, route } from "@/lib/http";
import { SPORTS } from "@/lib/sports";

export const maxDuration = 60;

/** Daily from Vercel Cron, which sends CRON_SECRET as a bearer token. */
export const GET = route(async (req) => {
  const want = Buffer.from(`Bearer ${process.env.CRON_SECRET ?? ""}`), got = Buffer.from(req.headers.get("authorization") ?? "");
  if (!process.env.CRON_SECRET || want.length !== got.length || !timingSafeEqual(want, got)) throw new Fail(401, "Not allowed.");
  const key = process.env.YOUTUBE_API_KEY;
  return { verified: await verify(pool(), fetch, 60), refreshed: key ? await refresh(pool(), key, SPORTS.basketball.skills) : "off: YOUTUBE_API_KEY is not set" };
});
