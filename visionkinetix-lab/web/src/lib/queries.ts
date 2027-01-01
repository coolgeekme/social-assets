import { type Game, type GameSkill, cumulate } from "./assess";
import type { Athlete } from "./auth";
import { one, q } from "./db";
import { type Evidence, type Video, buildFeed } from "./feed";
import { sport } from "./sports";

export type Film = {
  id: string; athlete_id: string; title: string; played_on: string | null; segment: string; source: string; source_url: string | null; provider: string | null;
  status: string; size_bytes: string | null; duration_s: number | null; source_deleted_at: string | null; is_demo: boolean; created_at: string;
  stage: string | null; progress: number | null; message: string | null; error: string | null; error_code: string | null; ahead: number; attempts: number | null; max_attempts: number | null; cleanup: Cleanup | null; timings: Record<string, number> | null;
};
export type Cleanup = { at: string; removed: string[]; bytes: number; original: string | null; verified: boolean };
export type Obs = { id: string; type: string; skill: string; polarity: number; conf: number; t0: number; t1: number; outcome: string | null; status: string; note: string; detail: Record<string, unknown> };
export type Coverage = { duration_s: number; confirmed_s: number; probable_s: number; analyzed_s: number; number_reads: number; human: number; cuts: number; rim_s: number; ball_s: number; spans: [number, number][]; warnings: string[] };
export type Assessment = { id: string; withheld: boolean; coverage: Coverage; skills: GameSkill[]; pipeline: string; created_at: string };

const FILM = `select f.id, f.athlete_id, f.title, f.played_on::text, f.segment, f.source, f.source_url, f.provider, f.status, f.size_bytes, f.duration_s, f.source_deleted_at, f.is_demo, f.created_at,
  j.stage, j.progress, j.message, j.error, j.error_code, j.attempts, j.max_attempts, j.cleanup, j.timings,
  (select count(*)::int from jobs x where x.state = 'queued' and x.run_after < j.run_after and j.state = 'queued') as ahead from films f left join jobs j on j.film_id = f.id`;

export const films = (athleteId: string) => q<Film>(`${FILM} where f.athlete_id = $1 order by coalesce(f.played_on, f.created_at::date) desc, f.created_at desc`, [athleteId]);
export const film = (id: string) => one<Film>(`${FILM} where f.id = $1`, [id]);

export async function report(filmId: string): Promise<{ assessment: Assessment; observations: Obs[] } | null> {
  const assessment = await one<Assessment>("select id, withheld, coverage, skills, pipeline, created_at from assessments where film_id = $1", [filmId]);
  if (!assessment) return null;
  return { assessment, observations: await q<Obs>("select id, type, skill, polarity, conf, t0, t1, outcome, status, note, detail from observations where assessment_id = $1 order by t0", [assessment.id]) };
}

export async function skillStates(a: Athlete) {
  const rows = await q<{ film_id: string; title: string; date: string; withheld: boolean; skills: GameSkill[] }>(
    "select s.film_id, f.title, coalesce(f.played_on, f.created_at::date)::text || to_char(f.created_at, '\"T\"HH24:MI:SS') as date, s.withheld, s.skills from assessments s join films f on f.id = s.film_id where s.athlete_id = $1", [a.id]);
  const games: Game[] = rows;
  return { games, states: cumulate(sport(a.sport).skills, games) };
}

/** Plays that count toward a skill: benchmarked event types with a known result, newest film first. */
export const evidence = (athleteId: string) => q<Evidence>(
  `select f.id as film_id, f.title as film, o.t0, o.t1, o.note, o.outcome, o.polarity, o.skill, o.conf from observations o
   join assessments s on s.id = o.assessment_id join films f on f.id = s.film_id
   where s.athlete_id = $1 and o.polarity <> 0 and o.status = 'tested' and not s.withheld order by coalesce(f.played_on, f.created_at::date) desc, o.conf desc limit 400`, [athleteId]);

export async function feed(a: Athlete, size = 24) {
  const [{ states, games }, ev, videos, events] = await Promise.all([
    skillStates(a), evidence(a.id),
    q<Video>("select youtube_id, kind, title, channel, skills, embeddable from content where embeddable is not false"),
    q<{ item_key: string; action: string; at: string }>("select item_key, action, at::text from feed_events where athlete_id = $1 and at > now() - interval '60 days'", [a.id]),
  ]);
  return { games, states, items: buildFeed({ states, evidence: ev, videos, drills: sport(a.sport).drills, events, day: new Date().toISOString().slice(0, 10), size }) };
}
