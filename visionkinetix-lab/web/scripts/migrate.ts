import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { Client } from "pg";
import { loadEnv } from "./env";

/** Applies db/*.sql once each, in order, then syncs the content catalogue. Safe to run on every deploy. */
export async function migrate(url = process.env.DATABASE_URL) {
  if (!url) throw new Error("DATABASE_URL is not set");
  const db = new Client({ connectionString: url });
  await db.connect();
  try {
    await db.query("begin");                      // one transaction, so it also works through a connection pooler
    await db.query("select pg_advisory_xact_lock(727001)");
    await db.query("create table if not exists schema_migrations (name text primary key, at timestamptz not null default now())");
    const dir = path.join(import.meta.dirname, "../db"), done = new Set((await db.query("select name from schema_migrations")).rows.map((r) => r.name));
    for (const f of (await readdir(dir)).filter((x) => x.endsWith(".sql")).sort()) {
      if (done.has(f)) continue;
      await db.query(await readFile(path.join(dir, f), "utf8")); await db.query("insert into schema_migrations (name) values ($1)", [f]); console.log("applied", f);
    }
    await db.query("commit");
    const seed = JSON.parse(await readFile(path.join(import.meta.dirname, "../../content/seed.json"), "utf8")).basketball as { youtube_id: string; kind: string; title: string; channel?: string; skills: string[] }[];
    for (const v of seed) await db.query("insert into content (youtube_id, kind, title, channel, skills, source) values ($1,$2,$3,$4,$5,'seed') on conflict (youtube_id) do update set skills = excluded.skills, kind = excluded.kind", [v.youtube_id, v.kind, v.title, v.channel ?? null, v.skills]);
    console.log(`content: ${seed.length} videos`);
  } finally { await db.end(); }
}

if (process.argv[1]?.endsWith("migrate.ts")) { loadEnv(); await migrate(); }
