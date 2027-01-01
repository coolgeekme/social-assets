import type { Skill } from "./sports";

/** Mirrors worker/vklab/assess.py. Both are tested against sports/fixtures/assess_vectors.json. */
export type Level = "insufficient" | "priority" | "developing" | "strength";
export type Rated = { level: Level; confidence: "none" | "low" | "medium" | "high"; rate: number | null; lo: number | null; hi: number | null };

const Z = 1.2816;

export function wilson(good: number, n: number, z = Z): [number, number] {
  if (n <= 0) return [0, 1];
  const p = good / n, d = 1 + (z * z) / n, c = p + (z * z) / (2 * n), m = z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n));
  return [Math.max(0, (c - m) / d), Math.min(1, (c + m) / d)];
}

const r3 = (x: number) => Math.round(x * 1000) / 1000;

export function level(good: number, bad: number, min: number, target: number, meanConf: number): Rated {
  const n = good + bad;
  if (n < min) return { level: "insufficient", confidence: "none", rate: null, lo: null, hi: null };
  const [lo, hi] = wilson(good, n), r = good / n, width = hi - lo;
  return {
    level: r > target && lo >= target - 0.1 ? "strength" : r < target && hi <= target + 0.1 ? "priority" : "developing",
    confidence: n >= 25 && width < 0.2 && meanConf >= 0.75 ? "high" : n >= 12 && width < 0.3 && meanConf >= 0.6 ? "medium" : "low",
    rate: r3(r), lo: r3(lo), hi: r3(hi),
  };
}

export type GameSkill = Rated & { id: string; label: string; good: number; bad: number; unknown: number; experimental: number; mean_conf: number; need: number; target: number; summary: string; blind: string };
export type Game = { film_id: string; title: string; date: string; withheld: boolean; skills: GameSkill[] };
export type SkillState = Rated & {
  skill: Skill; good: number; bad: number; games: number; need: number; unknown: number; experimental: number;
  /** Change in success rate, last game vs. the games before it. Null until both sides have enough plays. */
  trend: number | null;
  history: { film_id: string; title: string; date: string; rate: number | null; good: number; n: number }[];
};

const DECAY = 0.75;      // each older game counts three quarters as much as the one after it

/** Current skill picture from every analyzed game, newest first in weight. */
export function cumulate(skills: Skill[], games: Game[]): SkillState[] {
  const G = [...games].sort((a, b) => a.date.localeCompare(b.date));
  return skills.map((skill) => {
    let good = 0, bad = 0, wg = 0, wb = 0, conf = 0, unknown = 0, experimental = 0, used = 0;
    const history: SkillState["history"] = [];
    G.forEach((g, i) => {
      const s = g.skills.find((x) => x.id === skill.id);
      if (!s || g.withheld) return;
      const w = DECAY ** (G.length - 1 - i), n = s.good + s.bad;
      good += s.good; bad += s.bad; wg += w * s.good; wb += w * s.bad; conf += n * s.mean_conf; unknown += s.unknown; experimental += s.experimental;
      if (n) { used++; history.push({ film_id: g.film_id, title: g.title, date: g.date, rate: n >= 3 ? s.good / n : null, good: s.good, n }); }
    });
    const n = good + bad, k = wg + wb > 0 ? n / (wg + wb) : 1;                 // keep the real sample size, shift the mix toward recent games
    const R = level(wg * k, wb * k, skill.min, skill.target, n ? conf / n : 0);
    const last = history.at(-1), prev = history.slice(0, -1), pn = prev.reduce((a, h) => a + h.n, 0), pg = prev.reduce((a, h) => a + h.good, 0);
    return { ...R, skill, good, bad, games: used, need: Math.max(0, skill.min - n), unknown, experimental, history, trend: last && last.n >= 3 && pn >= 3 ? last.good / last.n - pg / pn : null };
  });
}
