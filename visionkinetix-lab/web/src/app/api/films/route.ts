import { randomUUID } from "node:crypto";
import { q } from "@/lib/db";
import { filmOpen } from "@/lib/config";
import { Fail, athlete, body, confirmed, limit, route } from "@/lib/http";
import { inboxPath } from "@/lib/inbox";
import { readLink } from "@/lib/links";
import { claimFilm } from "@/lib/quota";
import { NewFilm } from "@/lib/schemas";
import { sport } from "@/lib/sports";

export const POST = route(async (req) => {
  const u = await confirmed();                         // film of a minor is only ever added by the parent
  const { a } = await athlete(), b = await body(req, NewFilm);
  if (sport(a.sport).analysis !== "available") throw new Fail(409, `Film analysis isn't ready for ${sport(a.sport).name.toLowerCase()} yet.`, "sport_unavailable");
  if (!filmOpen()) throw new Fail(503, "Film isn't open yet. Your training feed and drills work now.", "film_closed");
  await limit(`film:${u.id}`, 60, 1440);
  let url: string | null = null, provider: string | null = null, status = "awaiting_file", key: string | null = null, size: number | null = null, note: string | null = null;
  if (b.source === "link") {
    const l = readLink(b.url ?? "");
    if ("error" in l) throw new Fail(400, l.error, "bad_link");
    url = l.url; provider = l.provider; note = l.note;
    if (l.fetchable) status = "queued";
  }
  if (b.source === "inbox") {
    const f = await inboxPath(b.inbox_file ?? "");
    key = `inbox:${f.path}`; size = f.size; status = "queued";
  }
  const id = randomUUID(), sql = `insert into films (id, athlete_id, title, played_on, segment, source, source_url, provider, team_color, opponent_color, status, storage_key, size_bytes, rights_confirmed_at)
     values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13, now())`, args = [id, a.id, b.title, b.played_on, b.segment, b.source, url, provider, b.team_color, b.opponent_color, status, key, size];
  if (status !== "queued") await q(sql, args);
  else await claimFilm(u.id, id, async (c) => { await c.query(sql, args); await c.query("insert into jobs (film_id, stage, message) values ($1, 'queued', 'Waiting for the analyzer')", [id]); });
  return { id, status, note };
});
