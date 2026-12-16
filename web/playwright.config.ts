import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

/**
 * End-to-end tests run against a production build of the web app (port 3100) and a fresh
 * backend with its own database (port 8100), so they never touch your dev data.
 * Run with: npm run test:e2e (isolated build directory, API target and provider-free environment).
 */
const BACKEND = path.resolve(__dirname, "../backend");
const DB = path.join(BACKEND, "data", "e2e.db");
const WEB = "http://localhost:3100";

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: WEB,
    channel: "chrome",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
  },
  projects: [
    { name: "desktop", testIgnore: /intro-phone/, use: { ...devices["Desktop Chrome"], channel: "chrome", viewport: { width: 1280, height: 860 } } },
    // Phones: Chrome with each phone's size, touch and user agent (the video must play on both).
    { name: "pixel", testMatch: /intro-phone/, use: { ...devices["Pixel 7"], channel: "chrome" } },
    { name: "iphone", testMatch: /intro-phone/, use: { ...devices["iPhone 13"], defaultBrowserType: "chromium", channel: "chrome" } },
  ],
  webServer: [
    {
      // python -m avoids a stale uvicorn script shebang when a checkout/venv moves folders.
      command: `rm -f "${DB}" "${DB}-wal" "${DB}-shm" && cd "${BACKEND}" && exec uv run python -m uvicorn app.main:create_app --factory --port 8100 --timeout-graceful-shutdown 1`,
      url: "http://127.0.0.1:8100/api/health",
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        APP_ENV: "dev",
        DEMO_MODE: "true",
        DEMO_LANGUAGE: "hi", // the original demo-story assertions use this fixture language
        DATABASE_URL: `sqlite:///${DB}`,
        JURY_POOL_SIZE: "0", // no background SQLite writes during the browser suite
        SECRET_KEY: "e2e-secret-key-that-is-long-enough-1234567890",
        PUBLIC_WEB_URL: WEB,
        PUBLIC_API_URL: "http://127.0.0.1:8100", // live updates connect here directly with a ticket
        CORS_ORIGINS: WEB,
        SCHEDULER_ENABLED: "false",
        DEMO_NIGHTLY_RESET: "false",
        DATABASE_ADMIN_URL: "",
        WHATSAPP_PROVIDER: "simulator",
        TELEPHONY_PROVIDER: "browser",
        LYZR_DICTATION_ENABLED: "false",
        GEMINI_API_KEY_SECONDARY: "",
        LOGIN_RATE_LIMIT_PER_MINUTE: "500",
        // All browser contexts share the local proxy IP. Allow the full offline
        // regression's burst without changing the deployed default of 60/min.
        PUBLIC_RATE_LIMIT_PER_MINUTE: "500",
        JURY_START_PER_MINUTE: "500", // the browser suite opens more practice workspaces than one visitor would
        STORAGE_DIR: path.join(BACKEND, "data", "e2e-uploads"),
        BACKUP_DIR: path.join(BACKEND, "data", "e2e-backups"),
        SARVAM_API_KEY: "",
        GEMINI_API_KEY: "",
        LYZR_API_KEY: "",
        PIN_PEPPER: "e2e-pin-pepper-not-a-secret-0123456789",
      },
    },
    {
      command: "npx next start -p 3100",
      url: WEB + "/login",
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
