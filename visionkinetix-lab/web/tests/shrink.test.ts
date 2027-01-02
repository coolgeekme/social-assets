import { mkdtempSync, rmSync, statfsSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { expect, test } from "vitest";
import { BITRATE, fit, longEnough, seconds } from "../src/lib/shrink-plan";
import { local } from "../src/lib/storage/local";

test("film is sized to what the analyzer reads, and never made bigger", () => {
  expect(fit(3840, 2160)).toEqual({ width: 1280, height: 720, bitrate: BITRATE }); expect(fit(1920, 1080)).toMatchObject({ width: 1280, height: 720 });
  expect(fit(854, 480)).toMatchObject({ width: 854, height: 480 }); expect(fit(854, 480).bitrate).toBeLessThan(BITRATE);
  for (const [w, h] of [[1919, 1079], [1080, 1920], [4096, 1716], [641, 361]]) { const f = fit(w, h); expect(f.width % 2 + f.height % 2).toBe(0); expect(f.width).toBeLessThanOrEqual(1280); expect(f.width / f.height).toBeCloseTo(w / h, 1); }
});

test("a half fits in well under a gigabyte", () => expect((fit(3840, 2160).bitrate / 8) * 32 * 60).toBeLessThan(0.5e9));

test("cut times read the way people type them", () => {
  expect(["12:30", "1:02:30", "0:05", "45", " 3:00 ", ""].map(seconds)).toEqual([750, 3750, 5, 45, 180, null]);
  for (const x of ["abc", "12:75", "-3", "1:2:3:4", "12.5"]) expect(seconds(x), x).toBeUndefined();
  expect(longEnough(0, 3)).toBe(false); expect(longEnough(5, 15)).toBe(true);
});

test("disk space promised to other uploads isn't promised twice", async () => {
  const d = mkdtempSync(path.join(tmpdir(), "vk-")), was = process.env.VK_DATA_DIR; process.env.VK_DATA_DIR = d;
  try {
    const s = statfsSync(d), free = s.bavail * s.bsize;
    await expect(local.begin("films/a/source", 1e6, 0)).resolves.toBeNull(); await expect(local.begin("films/b/source", 1e6, free - 2e9)).rejects.toMatchObject({ status: 507 });
  } finally { rmSync(d, { recursive: true, force: true }); if (was === undefined) delete process.env.VK_DATA_DIR; else process.env.VK_DATA_DIR = was; }
});
