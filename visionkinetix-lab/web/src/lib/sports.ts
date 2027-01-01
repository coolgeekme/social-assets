import basketball from "@sports/basketball.json";
import pickleball from "@sports/pickleball.json";
import swimming from "@sports/swimming.json";

export type Skill = { id: string; label: string; min: number; target: number; unit: string; good: string; bad: string; signals: string[]; blind: string; keywords?: string[] };
export type Measure = { label: string; unit: string; of?: number; start: number; goal: number; lower?: boolean };
export type Drill = { id: string; skill: string; title: string; minutes: number; per_week: number; equipment: string; why: string; steps: string[]; measure: Measure };
export type Sport = { id: string; name: string; analysis: string; positions: string[]; levels: string[]; cues: { id: string; label: string; type: string; used: string; note?: string }[]; skills: Skill[]; drills: Drill[] };

export const SPORTS: Record<string, Sport> = { basketball, pickleball, swimming } as unknown as Record<string, Sport>;
export const sport = (id: string): Sport => SPORTS[id] ?? SPORTS.basketball;
export const COLORS = ["black", "white", "gray", "red", "maroon", "orange", "yellow", "gold", "green", "blue", "navy", "sky blue", "purple", "pink"] as const;   // must match worker/vklab/appearance.py
