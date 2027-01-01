import { existsSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { type Page, expect, test } from "@playwright/test";
import { CLIP, DATA } from "./setup";

const shot = async (p: Page, n: string) => { if (process.env.VK_SHOTS) await p.screenshot({ path: path.join(process.env.VK_SHOTS, `${n}.png`) }); };
const files = (d: string): string[] => (existsSync(d) ? readdirSync(d, { recursive: true }).map((x) => path.join(d, String(x))).filter((x) => statSync(x).isFile()) : []);
const email = `parent-${Date.now()}@example.com`, pass = "correct horse battery";

test.describe.configure({ mode: "serial" });
let page: Page, filmId = "";
test.beforeAll(async ({ browser }) => {
  page = await (await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: process.env.VK_SHOTS ? 2 : 1 })).newPage();
  await page.route(/youtube|ytimg/, (r) => r.abort());        // the test never talks to YouTube
});
test.afterAll(() => page.close());

test("parent signs up and adds an athlete", async () => {
  await page.goto("/"); await shot(page, "01-landing");
  await page.goto("/feed"); await expect(page).toHaveURL(/login/);
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Test Parent"); await page.getByLabel("Email").fill(email); await page.getByLabel("Password").fill(pass);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/onboarding/);
  await page.getByLabel("Athlete's first name").fill("Demo"); await page.getByLabel("Jersey number").fill("23");
  await page.getByLabel("Shoe color").selectOption("green"); await page.getByLabel("Arm sleeve").selectOption("right");
  await page.getByRole("button", { name: "Save and add film" }).click();
  await expect(page).toHaveURL(/onboarding/);                 // consent is required
  await page.getByLabel(/parent or guardian/).check(); await shot(page, "02-onboarding");
  await page.getByRole("button", { name: "Save and add film" }).click();
  await expect(page).toHaveURL(/film\/new/);
});

test("before any film the feed says it is a starter mix", async () => {
  await page.goto("/feed"); await expect(page.getByText(/yet|too few/i).first()).toBeVisible();
});

test("a YouTube link is saved honestly, not analyzed", async () => {
  await page.goto("/film/new"); await page.getByRole("radio", { name: "Link" }).click();
  await page.getByLabel("Link to the film").fill("https://www.youtube.com/watch?v=Q9rqFgaMgBM");
  await expect(page.getByTestId("link-note")).toContainText("This link alone isn't enough"); await shot(page, "03-link");
  await page.getByLabel("Link to the film").fill("https://evil.example/x.mp4"); await expect(page.getByRole("button", { name: "Start analysis" })).toBeDisabled();
  await page.getByLabel("Link to the film").fill("https://www.youtube.com/watch?v=Q9rqFgaMgBM");
  await page.getByLabel("Name this film").fill("Saved link"); await page.getByLabel("Your team's jersey color").selectOption("white"); await page.getByLabel(/permission to use it/).check();
  await page.getByRole("button", { name: /Save link/ }).click();
  await expect(page.getByText("we can't analyze it yet")).toBeVisible();
});

test("an interrupted upload continues and the film is analyzed for real", async () => {
  test.setTimeout(600_000);
  let dropped = 0; await page.route(/\/parts\/2$/, (r) => (dropped++ < 2 ? r.abort("connectionreset") : r.continue()));
  await page.goto("/film/new"); await page.getByLabel("Recording").setInputFiles(CLIP);
  await page.getByLabel("Name this film").fill("vs Central"); await page.getByLabel("Your team's jersey color").selectOption("white"); await page.getByLabel("Other team's color").selectOption("red");
  await page.getByLabel(/permission to use it/).check(); await shot(page, "04-new-film");
  await page.getByRole("button", { name: "Start analysis" }).click();
  await expect(page.getByText("Find players, ball and rim in every frame")).toBeVisible({ timeout: 60_000 }); filmId = page.url().split("/").pop()!;
  expect(dropped).toBeGreaterThan(1);
  await expect.poll(async () => Number((await page.getByTestId("progress").textContent().catch(() => "0%"))!.replace("%", "")), { timeout: 240_000 }).toBeGreaterThan(5); await shot(page, "05-progress");
  // Too few sure seconds in this short clip, so the app asks once instead of guessing.
  await expect(page.getByRole("region", { name: "Point out the athlete" })).toBeVisible({ timeout: 560_000 }); await expect(page.getByAltText("").first()).toBeVisible(); await shot(page, "05b-confirm");
  for (const b of await page.getByRole("button", { name: /number looks like 23/ }).all()) await b.click();
  await page.getByRole("button", { name: /That's Demo/ }).click();
  await expect(page.getByText("Report ready")).toBeVisible({ timeout: 120_000 });
});

test("the report shows timed plays and proof of deletion", async () => {
  await expect(page.getByText("When we saw them")).toBeVisible({ timeout: 15_000 }); await expect(page.getByText("Film deleted.")).toBeVisible(); await shot(page, "06-report");
  if (process.env.VK_SHOTS) await page.screenshot({ path: path.join(process.env.VK_SHOTS, "07-report-full.png"), fullPage: true });
  expect(files(DATA)).toEqual([]);
  await expect(page.getByText(/\d of \d|more plays|Not enough/i).first()).toBeVisible();
});

test("feed, skills, drills and dashboard work", async () => {
  await page.goto("/feed"); await shot(page, "08-feed"); await expect(page.getByText("Why this:").first()).toBeVisible();
  await page.goto("/skills"); await expect(page.getByText("Nothing measured yet")).toHaveCount(0); await shot(page, "09-skills"); await expect(page.getByRole("heading").first()).toBeVisible();
  await page.goto("/drills"); await shot(page, "10-drills"); await expect(page.getByText(/per week|a week|times/i).first()).toBeVisible();
  await page.goto("/home"); await expect(page.locator("dd").nth(1)).not.toHaveText("0:00"); await shot(page, "11-home"); await expect(page.getByRole("heading").first()).toBeVisible();
});

test("another family can't see it", async ({ browser }) => {
  const url = filmId;
  const other = await (await browser.newContext({ baseURL: "http://localhost:3210" })).newPage();
  expect((await other.request.get(`/api/films/${url}`)).status()).toBe(401);
  await other.goto("/signup"); await other.getByLabel("Your name").fill("Other"); await other.getByLabel("Email").fill(`other-${Date.now()}@example.com`); await other.getByLabel("Password").fill(pass); await other.getByRole("button", { name: "Create account" }).click(); await expect(other).toHaveURL(/onboarding/);
  for (const m of ["get", "delete"] as const) expect((await other.request[m](`/api/films/${url}`, { headers: { origin: "http://localhost:3210" } })).status()).toBe(404);
  expect((await other.request.post("/api/auth/logout", { headers: { origin: "https://evil.example" } })).status()).toBe(403); await other.close();
});

test("parent deletes the film and its report", async () => {
  await page.goto("/film"); await page.getByText("vs Central").first().click(); page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Delete film and report" }).click(); await expect(page).toHaveURL(/\/film$/); await expect(page.getByText("vs Central")).toHaveCount(0);
});
