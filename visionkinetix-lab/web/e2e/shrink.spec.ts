import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { type Page, expect, test } from "@playwright/test";
import { Client } from "pg";
import { CLIP, DATA, DB } from "./setup";

// Film is made smaller in a real browser before it's sent. Checks what actually reached the server.
const OUT = path.dirname(DATA), BIG = path.join(OUT, "e2e-phone.mp4"), probe = (f: string) => JSON.parse(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration,size:format_tags:stream=codec_type,width,height,avg_frame_rate", "-of", "json", f]).toString());
const sql = async (s: string, a: unknown[]) => { const c = new Client({ connectionString: DB }); await c.connect(); try { return (await c.query(s, a)).rows; } finally { await c.end(); } };
test.describe.configure({ mode: "serial" });
let page: Page;
test.beforeAll(async ({ browser }) => {
  // Like a phone: 4K, 45 Mbps, with sound, a date and a location.
  if (!existsSync(BIG)) execFileSync("ffmpeg", ["-v", "error", "-y", "-i", CLIP, "-f", "lavfi", "-i", "sine=440:duration=21", "-vf", "scale=3840:2160,noise=alls=7:allf=t,fps=30", "-c:v", "libx264", "-preset", "ultrafast", "-b:v", "45M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-metadata", "location=+33.0000-117.0000/", "-metadata", "creation_time=2026-12-20T18:00:00Z", BIG]);
  page = await (await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })).newPage();
  await page.goto("/signup"); await page.getByLabel("Your name").fill("Test Parent"); await page.getByLabel("Email").fill(`shrink-${Date.now()}@example.com`); await page.getByLabel("Password").fill("correct horse battery"); await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Athlete's first name").fill("Demo"); await page.getByLabel("Jersey number").fill("23"); await page.getByLabel(/parent or guardian/).check(); await page.getByRole("button", { name: "Save and add film" }).click(); await expect(page).toHaveURL(/film\/new/);
});
test.afterAll(() => page.close());

async function add(name: string, cut?: [string, string]) {
  await page.goto("/film/new"); await page.getByLabel("Recording").setInputFiles(BIG);
  if (cut) { await page.getByText("Cut warmups").click(); await page.getByLabel("Start at").fill("nope"); await expect(page.getByRole("button", { name: "Start analysis" })).toBeDisabled(); await page.getByLabel("Start at").fill(cut[0]); await page.getByLabel("Stop at").fill(cut[1]); }
  await page.getByLabel("Name this film").fill(name); await page.getByLabel("Your team's jersey color").selectOption("white"); await page.getByLabel(/permission to use it/).check();
  await page.getByRole("button", { name: "Start analysis" }).click(); await expect(page).toHaveURL(/film\/[0-9a-f-]{36}/); return page.url().split("/").pop()!;
}
const sent = (id: string) => path.join(DATA, "films", id, "source");
/** Our copy is deleted after analysis, so take ours while it's still there. */
async function caught(id: string) { const to = path.join(OUT, `e2e-sent-${id}.mp4`); await expect.poll(async () => (await sql("select status from films where id = $1", [id]))[0].status, { timeout: 200_000, intervals: [250] }).toMatch(/queued|processing/); copyFileSync(sent(id), to); return to; }

test("a 4K film is shrunk here first, without sound or location", async () => {
  const id = await add("Shrunk"); await expect(page.getByText("Step 1 of 2")).toBeVisible(); await expect(page.getByRole("button", { name: "Send full file instead" })).toBeVisible();
  const f = await caught(id), j = probe(f), big = statSync(BIG).size, now = statSync(f).size; console.log(`${(big / 1e6).toFixed(1)} MB became ${(now / 1e6).toFixed(1)} MB`);
  expect(now).toBeLessThan(big / 10); expect(j.streams).toHaveLength(1); expect(j.streams[0]).toMatchObject({ codec_type: "video", width: 1280, height: 720 });
  const [n, d] = j.streams[0].avg_frame_rate.split("/").map(Number); expect(n / d).toBeCloseTo(15, 0); expect(Number(j.format.duration)).toBeCloseTo(Number(probe(BIG).format.duration), 0);
  expect(JSON.stringify(j.format.tags ?? {})).not.toMatch(/33\.0000|location|2026-12-20/);
  // Nothing is left behind in the browser.
  await expect.poll(() => page.evaluate(async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle("film", { create: true }); const n = []; for await (const k of (d as unknown as { keys(): AsyncIterable<string> }).keys()) n.push(k); return [...n, ...Object.keys(localStorage).filter((k) => k.startsWith("small:"))]; })).toEqual([]);
});

test("a cut film keeps the times of the family's own copy", async () => {
  const id = await add("Cut", ["0:05", "0:15"]), f = await caught(id); expect(Number(probe(f).format.duration)).toBeCloseTo(10, 0);
  expect((await sql("select start_s from films where id = $1", [id]))[0].start_s).toBe(5);
});

test("closing the page after shrinking doesn't mean shrinking again", async () => {
  await sql("delete from film_uses", []); await page.route(/\/parts\/\d+$/, (r) => r.abort("connectionreset"));
  const id = await add("Closed"); await expect(page.getByTestId("saved")).toBeVisible({ timeout: 120_000 }); page.once("dialog", (d) => d.accept()); await page.reload(); await page.unroute(/\/parts\/\d+$/);
  await caught(id);                                            // finished without picking the file again
});

test("without the browser's video tools, the full file can still go", async () => {
  await page.addInitScript(() => { delete (globalThis as Record<string, unknown>).VideoEncoder; });
  const id = await add("Full"), f = await caught(id); expect(statSync(f).size).toBe(statSync(BIG).size); expect(readdirSync(path.dirname(sent(id)))).toContain("source");
});
