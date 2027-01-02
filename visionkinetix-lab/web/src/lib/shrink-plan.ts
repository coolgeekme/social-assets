/** What the analyzer reads. Anything above this is thrown away when it opens the film, so there's no reason to send it. */
export const FPS = 15, WIDTH = 1280;
/** Bits per second at 1280x720. See "Smaller film" in docs/BENCHMARK.md for what was measured above and below this. */
export const BITRATE = 1_500_000;
export const CODECS = ["avc", "hevc", "vp9", "av1"] as const;       // in order of how easily everything opens them

export type Range = { start: number; end: number | null };
export type Ask = Range & { file: File; out: string };
export type Why = "unsupported" | "unreadable" | "small" | "space" | "range" | "failed";
export type Say = { kind: "at"; p: number; bytes: number } | { kind: "done"; start: number; seconds: number } | { kind: "no"; why: Why; detail?: string };

export const longEnough = (a: number, b: number) => b - a >= 5;
export function fit(w: number, h: number) {
  const k = Math.min(1, WIDTH / w), even = (x: number) => Math.max(2, Math.round((x * k) / 2) * 2), width = even(w), height = even(h);
  return { width, height, bitrate: Math.round(BITRATE * Math.min(1.5, Math.max(0.35, (width * height) / (1280 * 720)))) };
}

/** "12:30" or "1:02:30" to seconds. Empty means not set. */
export function seconds(s: string): number | null | undefined {
  const t = s.trim(); if (!t) return null;
  return /^\d{1,3}(:[0-5]?\d){0,2}$/.test(t) ? t.split(":").reduce((a, x) => a * 60 + Number(x), 0) : undefined;
}
