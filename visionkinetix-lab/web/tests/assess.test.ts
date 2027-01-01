import { describe, expect, it } from "vitest";
import vectors from "../../sports/fixtures/assess_vectors.json";
import { type Game, type GameSkill, cumulate, level } from "@/lib/assess";
import { SPORTS } from "@/lib/sports";

const skills = SPORTS.basketball.skills;
const game = (id: string, date: string, s: Record<string, [number, number]>, withheld = false): Game => ({
  film_id: id, title: id, date, withheld,
  skills: Object.entries(s).map(([k, [good, bad]]) => ({ id: k, good, bad, unknown: 0, experimental: 0, mean_conf: 0.8 }) as GameSkill),
});
const of = (g: Game[], id: string) => cumulate(skills, g).find((s) => s.skill.id === id)!;

describe("level", () => {
  it.each(vectors)("matches the worker for $good good, $bad bad", (v) => expect(level(v.good, v.bad, v.min, v.target, v.conf)).toEqual(v.out));
});

describe("cumulate", () => {
  it("adds up evidence that was too thin in any single game", () => {
    expect(of([game("a", "2027-01-01", { shooting: [0, 3] })], "shooting").level).toBe("insufficient");
    expect(of([game("a", "2027-01-01", { shooting: [0, 3] }), game("b", "2027-01-08", { shooting: [0, 3] })], "shooting").level).toBe("priority");
  });
  it("weights recent games more", () => {
    const up = of([game("a", "2027-01-01", { shooting: [1, 9] }), game("b", "2027-01-08", { shooting: [9, 1] })], "shooting");
    const down = of([game("a", "2027-01-01", { shooting: [9, 1] }), game("b", "2027-01-08", { shooting: [1, 9] })], "shooting");
    expect(up.rate!).toBeGreaterThan(0.5); expect(down.rate!).toBeLessThan(0.5);
    expect(up.trend).toBeCloseTo(0.8); expect(down.trend).toBeCloseTo(-0.8);
  });
  it("ignores games where identity was withheld", () => expect(of([game("a", "2027-01-01", { shooting: [0, 10] }, true)], "shooting").good + of([game("a", "2027-01-01", { shooting: [0, 10] }, true)], "shooting").bad).toBe(0));
  it("gives no trend from tiny samples", () => expect(of([game("a", "2027-01-01", { shooting: [1, 1] }), game("b", "2027-01-08", { shooting: [3, 1] })], "shooting").trend).toBeNull());
});
