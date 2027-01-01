// npm run db:seed-demo   adds a clearly labelled demo family so the app can be explored without film.
// The reports in bench/results/demo/ are real pipeline output from computer-generated games. None of the numbers are typed in by hand.
import { randomBytes } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { Client } from "pg";
import { hashPassword } from "../src/lib/password";
import { loadEnv } from "./env";

type Report = { sport: string; pipeline: string; coverage: object; skills: object[]; withheld: boolean; observations: { type: string; skill: string; polarity: number; conf: number; t0: number; t1: number; outcome: string | null; status: string; note: string; detail: object }[] };
const DIR = path.join(import.meta.dirname, "../../bench/results/demo"), EMAIL = "demo@example.com";

export async function seedDemo(url = process.env.DATABASE_URL, password = process.env.DEMO_PASSWORD ?? randomBytes(9).toString("base64url")) {
  if ((process.env.APP_URL ?? "").startsWith("https://") && !process.env.ALLOW_DEMO) throw new Error("This is a public site. Set ALLOW_DEMO=1 if you really want a demo login on it.");
  const files = (await readdir(DIR)).filter((f) => f.endsWith(".json")).sort(), db = new Client({ connectionString: url });
  await db.connect();
  try {
    await db.query("begin"); await db.query("delete from users where email = $1", [EMAIL]);
    const u = (await db.query("insert into users (email, name, role, password_hash) values ($1, 'Demo parent', 'parent', $2) returning id", [EMAIL, await hashPassword(password)])).rows[0].id;
    const a = (await db.query("insert into athletes (owner_id, name, sport, position, level, jersey_number, shoe_color, sleeve, wristband, consent_at, consent_version, is_demo) values ($1, 'Demo Player', 'basketball', 'Point guard', 'JV', '23', 'green', 'right', 'left', now(), 'demo', true) returning id", [u])).rows[0].id;
    for (const [i, f] of files.entries()) {
      const r = JSON.parse(await readFile(path.join(DIR, f), "utf8")) as Report, when = new Date(Date.now() - (files.length - i) * 7 * 864e5);
      const film = (await db.query("insert into films (athlete_id, title, played_on, segment, source, status, duration_s, rights_confirmed_at, is_demo, created_at) values ($1,$2,$3,'clip','demo','ready',$4,now(),true,$5) returning id", [a, `Synthetic game ${i + 1}`, when.toISOString().slice(0, 10), (r.coverage as { duration_s: number }).duration_s, when])).rows[0].id;
      const s = (await db.query("insert into assessments (film_id, athlete_id, sport, pipeline, coverage, skills, withheld) values ($1,$2,$3,$4,$5,$6,$7) returning id", [film, a, r.sport, r.pipeline, JSON.stringify(r.coverage), JSON.stringify(r.skills), r.withheld])).rows[0].id;
      for (const o of r.observations) await db.query("insert into observations (assessment_id, type, skill, polarity, conf, t0, t1, outcome, status, note, detail) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)", [s, o.type, o.skill, o.polarity, o.conf, o.t0, o.t1, o.outcome, o.status, o.note, JSON.stringify(o.detail)]);
    }
    await db.query("commit"); return { email: EMAIL, password, games: files.length };
  } catch (e) { await db.query("rollback"); throw e; } finally { await db.end(); }
}

if (process.argv[1]?.endsWith("seed-demo.ts")) { loadEnv(); const r = await seedDemo(); console.log(`Demo family ready with ${r.games} synthetic games.\n  email    ${r.email}\n  password ${r.password}`); }
