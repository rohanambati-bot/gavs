import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "tests/e2e",
  testMatch: "immersive-tour.spec.ts",
  workers: 1,
  retries: 0,
  timeout: 150_000,
  expect: { timeout: 25_000 },
  reporter: "json",
  use: {
    ...devices["Pixel 7"],
    baseURL: "https://har-gram-hisab.vercel.app",
    navigationTimeout: 30_000,
    actionTimeout: 25_000,
  },
});
