// VK_SOAK_GB=15 npx playwright test soak   sends a full-size game through a real browser, crashing the server on the way.
import { execFileSync } from "node:child_process";
import { mkdirSync, openSync, closeSync, ftruncateSync, readdirSync, statSync, writeSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { DATA, killWeb, startWeb } from "./setup";

const GB = Number(process.env.VK_SOAK_GB ?? 0), sha = (f: string) => execFileSync("sha256sum", [f], { maxBuffer: 1e6 }).toString().split(" ")[0];

test("a full-size recording survives a crash and a closed tab", async ({ page }) => {
  test.skip(!GB, "set VK_SOAK_GB"); test.setTimeout(30 * 60_000);
  const size = Math.round(GB * 1e9), src = path.join(DATA, "..", "soak.mp4"); mkdirSync(path.dirname(src), { recursive: true });
  const f = openSync(src, "w"); ftruncateSync(f, size); for (let i = 0; i < size; i += 7_340_033) writeSync(f, `vk${i}|`, i); closeSync(f);      // mostly empty, with marks that expose any misplaced part
  await page.goto("/signup"); await page.getByLabel("Your name").fill("Soak"); await page.getByLabel("Email").fill("soak@example.com"); await page.getByLabel("Password").fill("correct horse battery"); await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Athlete's first name").fill("Demo"); await page.getByLabel("Jersey number").fill("23"); await page.getByLabel(/parent or guardian/).check(); await page.getByRole("button", { name: "Save and add film" }).click();
  const begin = async () => { await page.getByLabel("Recording").setInputFiles(src); await page.getByLabel("Name this film").fill("Full half"); await page.getByLabel("Your team's jersey color").selectOption("white"); await page.getByLabel(/permission to use it/).check(); await page.getByRole("button", { name: "Start analysis" }).click(); };
  // The largest browser process, in MB. File bytes don't show up in the JS heap, so ask the system.
  let peak = 0; const watch = setInterval(() => { try { peak = Math.max(peak, ...execFileSync("ps", ["-C", "chrome,chromium,chrome-headless,chrome-headless-shell", "-o", "rss="]).toString().trim().split("\n").map((x) => Number(x) / 1024)); } catch { /* none running */ } }, 2000);
  let parts = 0; page.on("response", (r) => { if (/\/parts\/\d+$/.test(r.url()) && r.ok()) { parts++; } });
  const t0 = Date.now(), total = Math.ceil(size / (16 * 2 ** 20)); await page.waitForURL(/film\/new/); await begin();
  if (GB > 1.5) await page.getByRole("button", { name: /^Send \d/ }).click({ timeout: 60_000 });           // not a real video, so it can't be shrunk; big files ask first
  await expect.poll(() => parts, { timeout: 20 * 60_000, intervals: [200] }).toBeGreaterThan(total * 0.25);
  killWeb(); await page.waitForTimeout(3000); startWeb();                                              // the page must carry on by itself
  const at = parts; await expect.poll(() => parts, { timeout: 20 * 60_000, intervals: [200] }).toBeGreaterThan(Math.max(at + 3, total * 0.5));
  await page.goto("/film"); await page.getByText("Full half").first().click();                          // tab closed; come back later and pick the same file
  await page.getByTestId("file").setInputFiles(src);
  const dir = path.join(DATA, "films"), dst = () => path.join(dir, readdirSync(dir)[0], "source"); await expect(page.getByText(/Waiting for the analyzer|in line|queue/i).first()).toBeVisible({ timeout: 20 * 60_000 });
  expect(statSync(dst()).size).toBe(size); const secs = (Date.now() - t0) / 1000; expect(sha(dst())).toBe(sha(src));
  console.log(JSON.stringify({ gb: GB, seconds: Math.round(secs), parts: total, browserPeakMB: Math.round(peak) })); clearInterval(watch); expect(peak).toBeGreaterThan(0); expect(peak).toBeLessThan(1200);
  execFileSync("rm", ["-f", src]);
});
