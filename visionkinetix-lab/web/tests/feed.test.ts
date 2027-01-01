import { describe, expect, it } from "vitest";
import seed from "../../content/seed.json";
import { type Game, type GameSkill, cumulate } from "@/lib/assess";
import { type Evidence, type Video, buildFeed } from "@/lib/feed";
import { SPORTS } from "@/lib/sports";

const S = SPORTS.basketball, videos = seed.basketball.map((v) => ({ ...v, channel: null, embeddable: null })) as Video[];
const game = (s: Record<string, [number, number]>): Game => ({ film_id: "f1", title: "vs Central", date: "2027-01-02", withheld: false, skills: Object.entries(s).map(([id, [good, bad]]) => ({ id, good, bad, unknown: 0, experimental: 0, mean_conf: 0.8 }) as GameSkill) });
const miss: Evidence = { film_id: "f1", film: "vs Central", t0: 312.4, t1: 313, note: "Shot at the rim missed", outcome: "missed", polarity: -1, skill: "finishing", conf: 0.8 };
const make: Evidence = { ...miss, t0: 100, note: "Shot at the rim went in", outcome: "made", polarity: 1 };
const build = (g: Game[], over: Partial<Parameters<typeof buildFeed>[0]> = {}) => buildFeed({ states: cumulate(S.skills, g), evidence: [make, miss], videos, drills: S.drills, events: [], day: "2027-01-03", ...over });
const share = (f: ReturnType<typeof build>, k: string) => f.filter((i) => i.skill === k).length;

describe("buildFeed", () => {
  const weak = build([game({ finishing: [1, 9], defense: [9, 1] })]);
  it("is driven by what the film showed", () => {
    expect(weak[0].skill).toBe("finishing");
    expect(share(weak, "finishing")).toBeGreaterThan(share(weak, "defense"));
    const other = build([game({ finishing: [9, 1], defense: [1, 9] })]);
    expect(other[0].skill).toBe("defense"); expect(share(other, "defense")).toBeGreaterThan(share(other, "finishing"));
  });
  it("shows the exact plays behind a pick, misses first", () => {
    const f = weak.find((i) => i.skill === "finishing")!;
    expect(f.reason).toContain("1 of 10"); expect(f.evidence[0]).toMatchObject({ t0: 312.4, film_id: "f1" }); expect(f.evidence.every((e) => e.polarity < 0)).toBe(true);
  });
  it("says so when there is no evidence", () => { const f = build([]); expect(f.length).toBeGreaterThan(10); expect(f.every((i) => i.level === "insufficient" && /yet|too few/i.test(i.reason))).toBe(true); });
  it("changes when a new game changes the picture", () => {
    const before = build([game({ finishing: [1, 9], shooting: [6, 2] })]), after = build([game({ finishing: [1, 9], shooting: [6, 2] }), { ...game({ finishing: [18, 1], shooting: [0, 12] }), film_id: "f2", date: "2027-01-09" }]);
    expect(before[0].skill).toBe("finishing"); expect(after[0].skill).toBe("shooting");
  });
  it("rotates daily but is stable within a day", () => {
    const g = [game({ finishing: [1, 9] })], keys = (d: string) => build(g, { day: d }).map((i) => i.key).join();
    expect(keys("2027-01-03")).toBe(keys("2027-01-03")); expect(keys("2027-01-03")).not.toBe(keys("2027-01-04"));
  });
  it("drops hidden items, sinks seen ones and remembers saves", () => {
    const g = [game({ finishing: [1, 9] })], first = build(g)[0].key, at = "2027-01-03T10:00:00Z";
    expect(build(g, { events: [{ item_key: first, action: "hide", at }] }).some((i) => i.key === first)).toBe(false);
    expect(build(g, { events: [{ item_key: first, action: "view", at }] }).findIndex((i) => i.key === first)).not.toBe(0);
    expect(build(g, { events: [{ item_key: first, action: "save", at }] }).find((i) => i.key === first)!.saved).toBe(true);
  });
  it("never repeats an item, never runs one skill three times in a row, never serves a blocked embed", () => {
    expect(new Set(weak.map((i) => i.key)).size).toBe(weak.length);
    for (let i = 2; i < 12; i++) expect(weak[i].skill === weak[i - 1].skill && weak[i].skill === weak[i - 2].skill).toBe(false);
    expect(build([], { videos: videos.map((v) => ({ ...v, embeddable: false })) }).every((i) => i.kind === "drill")).toBe(true);
  });
});

describe("content seed", () => {
  it("has well-formed, unique ids and at least six videos per skill", () => {
    expect(videos.every((v) => /^[\w-]{11}$/.test(v.youtube_id))).toBe(true); expect(new Set(videos.map((v) => v.youtube_id)).size).toBe(videos.length);
    for (const s of S.skills) expect(videos.filter((v) => v.skills.includes(s.id)).length, s.id).toBeGreaterThanOrEqual(6);
  });
});
