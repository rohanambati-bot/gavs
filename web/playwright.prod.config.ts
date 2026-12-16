import { defineConfig, devices } from "@playwright/test";

// Production browser check (`npx playwright test -c playwright.prod.config.ts`). Never dials: the call step is skipped.
export default defineConfig({
  testDir: "tests/prod",
  workers: 1,
  retries: 0,
  timeout: 240_000,
  expect: { timeout: 25_000 },
  reporter: "list",
  use: { baseURL: process.env.CHECK_BASE ?? "https://har-gram-hisab.vercel.app", navigationTimeout: 45_000, actionTimeout: 25_000 },
  projects: [
    { name: "mobile-390", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
    { name: "desktop-1440", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
  ],
});
