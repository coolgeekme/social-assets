import type { SkillState } from "./assess";
import type { Drill } from "./sports";

export type Evidence = { film_id: string; film: string; t0: number; t1: number; note: string; outcome: string | null; polarity: number; skill: string; conf: number };
export type Video = { youtube_id: string; kind: "short" | "video"; title: string; channel: string | null; skills: string[]; embeddable: boolean | null };
export type FeedItem = {
  key: string; kind: "short" | "video" | "drill"; skill: string; skillLabel: string; level: SkillState["level"];
  reason: string; evidence: Evidence[]; video?: Video; drill?: Drill; saved: boolean;
};
type Event = { item_key: string; action: string; at: string };

const WEIGHT = { priority: 1, developing: 0.55, insufficient: 0.22, strength: 0.15 } as const;

/** Small stable hash, so the order changes from day to day but not between two refreshes a minute apart. */
function mix(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return (h >>> 0) / 4294967296;
}

export function need(s: SkillState): number {
  if (s.rate === null) return WEIGHT[s.level];
  return WEIGHT[s.level] + Math.max(0, s.skill.target - s.rate) * (s.confidence === "low" ? 0.6 : 1) + (s.trend !== null && s.trend < 0 ? Math.min(0.2, -s.trend * 0.5) : 0);
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

export function reason(s: SkillState): string {
  const n = s.good + s.bad, L = s.skill.label;
  if (s.level === "insufficient") return n === 0 ? `No ${s.skill.unit} seen on film yet. General ${L.toLowerCase()} work.` : `Only ${n} ${s.skill.unit} seen so far. Too few to judge, so this is general work.`;
  const base = `${s.good} of ${n} ${s.skill.unit} ${s.skill.good}`;
  if (s.level === "priority") return `${base}. Goal is ${pct(s.skill.target)}.`;
  if (s.level === "strength") return `${base}. Keep it sharp.`;
  return `${base}. Close to the ${pct(s.skill.target)} goal.`;
}

/**
 * Ranks training items by what the film showed. Skills get slots in proportion to need, so the biggest
 * gap leads without filling the whole feed. Seen items sink, hidden ones go, and the order rotates daily.
 */
export function buildFeed(a: { states: SkillState[]; evidence: Evidence[]; videos: Video[]; drills: Drill[]; events: Event[]; day: string; size?: number }): FeedItem[] {
  const hidden = new Set<string>(), saved = new Set<string>(), seen = new Map<string, number>(), now = Date.parse(a.day + "T23:59:59Z");
  for (const e of [...a.events].sort((x, y) => x.at.localeCompare(y.at))) {
    if (e.action === "hide") hidden.add(e.item_key);
    if (e.action === "save") saved.add(e.item_key);
    if (e.action === "unsave") saved.delete(e.item_key);
    if (e.action === "view" || e.action === "done") seen.set(e.item_key, Math.max(seen.get(e.item_key) ?? 0, (e.action === "done" ? 1.3 : 1) * Math.exp(-Math.max(0, now - Date.parse(e.at)) / (5 * 864e5))));
  }
  const queues = a.states.map((s) => {
    const ev = a.evidence.filter((e) => e.skill === s.skill.id).sort((x, y) => x.polarity - y.polarity || y.conf - x.conf);
    const proof = s.level === "strength" ? ev.filter((e) => e.polarity > 0) : ev.filter((e) => e.polarity < 0);
    const base = { skill: s.skill.id, skillLabel: s.skill.label, level: s.level, reason: reason(s), evidence: (proof.length ? proof : ev).slice(0, 3) };
    const items: (FeedItem & { score: number })[] = [
      ...a.videos.filter((v) => v.embeddable !== false && v.skills.includes(s.skill.id)).map((v) => ({ ...base, key: `yt:${v.youtube_id}`, kind: v.kind, video: v, saved: saved.has(`yt:${v.youtube_id}`), score: (v.kind === "short" ? 1 : 0.8) - 0.12 * v.skills.indexOf(s.skill.id) })),
      ...a.drills.filter((d) => d.skill === s.skill.id).map((d) => ({ ...base, key: `drill:${d.id}`, kind: "drill" as const, drill: d, saved: saved.has(`drill:${d.id}`), score: 0.88 })),
    ].filter((i) => !hidden.has(i.key)).map((i) => ({ ...i, score: i.score + 0.45 * mix(i.key + a.day) - 1.1 * (seen.get(i.key) ?? 0) }));
    return { need: need(s), items: items.sort((x, y) => y.score - x.score), given: 0 };
  });
  const out: FeedItem[] = [], used = new Set<string>();
  while (out.length < (a.size ?? 24)) {
    const last = out.at(-1), last2 = out.at(-2);
    const live = queues.filter((k) => k.items.some((i) => !used.has(i.key)));
    if (!live.length) break;
    // Highest need per slot already given; never three of one skill in a row while there's a choice.
    const open = live.filter((k) => !(last && last2 && last.skill === k.items[0].skill && last2.skill === k.items[0].skill));
    const k = (open.length ? open : live).reduce((b, c) => (c.need / (c.given + 1) > b.need / (b.given + 1) ? c : b));
    const avail = k.items.filter((i) => !used.has(i.key)), pick = avail.find((i) => i.kind !== last?.kind || i.kind === "short") ?? avail[0];
    used.add(pick.key); k.given++;
    const { score: _, ...item } = pick;
    out.push(item);
  }
  return out;
}
