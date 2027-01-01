import { defineConfig } from "@playwright/test";

// Runs against a production build with a throwaway database and data folder. See e2e/setup.ts.
export default defineConfig({
  testDir: "e2e", timeout: 240_000, fullyParallel: false, workers: 1, retries: 0, reporter: [["list"]],
  globalSetup: "./e2e/setup.ts",
  use: { baseURL: "http://localhost:3210", trace: "off", launchOptions: { executablePath: process.env.CHROMIUM_PATH } },
  projects: [{ name: "phone", use: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } }],
});
