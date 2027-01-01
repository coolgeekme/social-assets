// npm run verify:content            check every video still exists and can be embedded (no key needed)
// npm run verify:content -- --new   also look for new uploads (needs YOUTUBE_API_KEY)
import { Client } from "pg";
import { refresh, verify } from "../src/lib/content";
import { SPORTS } from "../src/lib/sports";
import { loadEnv } from "./env";

loadEnv();
const db = new Client({ connectionString: process.env.DATABASE_URL });
await db.connect();
try {
  const v = await verify(db); console.log(`${v.ok} can be embedded, ${v.blocked} can't and are now hidden, ${v.unreachable} not checked (YouTube unreachable)`);
  if (process.argv.includes("--new")) {
    const key = process.env.YOUTUBE_API_KEY;
    if (!key) console.log("Skipped new videos: YOUTUBE_API_KEY is not set."); else { const r = await refresh(db, key, SPORTS.basketball.skills); console.log(`${r.added} new videos from ${r.channels} channels`); }
  }
  if (v.unreachable) process.exitCode = 2;
} finally { await db.end(); }
