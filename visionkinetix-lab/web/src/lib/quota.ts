import type { PoolClient } from "pg";
import { limits } from "./config";
import { tx } from "./db";
import { Fail } from "./http";

/** Counts a film against the family's limits, or says why it can't be taken. Call before any storage or analysis is used. */
export async function claimFilm(owner: string, film: string, run: (c: PoolClient) => Promise<unknown> = async () => undefined): Promise<void> {
  const L = limits();
  await tx(async (c) => {
    await c.query("select pg_advisory_xact_lock(hashtextextended($1, 7))", [owner]);      // two tabs at once can't both take the last one
    const r = (await c.query(
      `select (select count(*)::int from film_uses where owner_id = $1 and film_id <> $2 and at > now() - interval '7 days') as week,
              (select count(*)::int from films f join athletes a on a.id = f.athlete_id where a.owner_id = $1 and f.id <> $2 and f.status in ('uploading', 'queued', 'processing', 'needs_confirmation')) as open,
              (select count(*)::int from jobs where state in ('queued', 'running')) as line`, [owner, film])).rows[0];
    if (r.week >= L.perWeek) throw new Fail(429, `You've sent ${r.week} films in the last 7 days, which is the limit. Try again in a few days.`, "week_limit");
    if (r.open >= L.atOnce) throw new Fail(429, `${r.open} of your films are still in progress. Add this one when one finishes.`, "open_limit");
    if (r.line >= L.inLine) throw new Fail(503, "We're at capacity right now. Try again in a few hours.", "busy");
    await c.query("insert into film_uses (film_id, owner_id) values ($1, $2) on conflict (film_id) do nothing", [film, owner]);
    await run(c);
  });
}
