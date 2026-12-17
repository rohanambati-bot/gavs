import { appendFileSync, mkdirSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// Timings and screenshots of a fresh visitor on production. Output: CHECK_OUT (default test-results/prod-check).
const OUT = process.env.CHECK_OUT ?? "test-results/prod-check";
mkdirSync(OUT, { recursive: true });
const record = (name: string, ms: number) => {
  const row = { project: test.info().project.name, name, ms: Math.round(ms), throttled: Boolean(process.env.CHECK_3G) };
  appendFileSync(`${OUT}/timings.jsonl`, JSON.stringify(row) + "\n");
};
const shot = (page: Page, name: string) => page.screenshot({ path: `${OUT}/${test.info().project.name}-${name}.png` });

// Problems the check fails on: console errors, uncaught errors, and spinners left spinning.
function watch(page: Page) {
  const errors: string[] = [];
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", e => errors.push(String(e)));
  page.on("requestfailed", r => r.failure()?.errorText !== "net::ERR_ABORTED" && console.log("FAILED", r.method(), r.url().slice(0, 120), r.failure()?.errorText));
  return errors;
}
async function noStuckSpinner(page: Page) {
  await expect(page.locator('[aria-busy="true"]:visible, .animate-spin:visible')).toHaveCount(0, { timeout: 8000 });
}
async function throttle(page: Page) {
  if (!process.env.CHECK_3G) return;
  const cdp = await page.context().newCDPSession(page);
  // Chrome DevTools "Fast 3G" preset.
  await cdp.send("Network.emulateNetworkConditions",
    { offline: false, latency: 562.5, downloadThroughput: 180_000, uploadThroughput: 84_375 });
}
const since = (t: number) => performance.now() - t;
// A click before React hydrates does nothing; wait until the start button has its handler.
async function hydrated(page: Page) {
  await page.waitForFunction(() => {
    const b = [...document.querySelectorAll("button")].find(x => x.textContent?.includes("Start guided experience"));
    return Boolean(b && Object.keys(b).some(k => k.startsWith("__reactProps")));
  }, undefined, { timeout: 45_000 });
}

async function openWelcome(page: Page, label: string) {
  const t = performance.now();
  // Clicks are timed after the background reservation, as for a visitor who reads for a few seconds.
  const reserved = page.waitForResponse(r => r.url().endsWith("/api/demo/jury/reserve"), { timeout: 20_000 }).catch(() => null);
  await page.goto("/welcome");
  await expect(page.getByRole("button", { name: "Start guided experience" })).toBeEnabled();
  await hydrated(page);
  record(`welcome ready (${label})`, since(t));
  await reserved;
}

test("speed: welcome, demo shop and tour start, cold then warm", async ({ page }) => {
  const errors = watch(page);
  await throttle(page);
  for (const label of ["cold", "warm"]) {
    await openWelcome(page, label);
    let t = performance.now();
    await page.getByRole("button", { name: "Explore the demo shop" }).click();
    await expect(page.locator('[data-tour="gold-book"]')).toBeVisible({ timeout: 60_000 });
    record(`demo shop → dashboard (${label})`, since(t));
    if (label === "cold") await shot(page, "dashboard");
    await openWelcome(page, `${label}, revisit`);
    t = performance.now();
    await page.getByRole("button", { name: "Start guided experience" }).click();
    await expect(page.getByTestId("product-tour")).toHaveAttribute("data-path-ready", "true", { timeout: 60_000 });
    record(`start tour → first step (${label})`, since(t));
    await page.getByTestId("product-tour").getByRole("button", { name: "Exit" }).click().catch(() => {});
  }
  expect(errors).toEqual([]);
});

test("guided tour, every step (call step skipped), then the job page", async ({ page }) => {
  test.skip(Boolean(process.env.CHECK_3G), "timed walk-through runs unthrottled");
  const errors = watch(page);
  const guide = page.getByTestId("product-tour");
  let t = performance.now();
  const step = async (n: number, name: string) => {
    await expect(guide).toHaveAttribute("data-stage", String(n));
    await expect(guide).toHaveAttribute("data-path-ready", "true");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `overflow at step ${n}`).toBe(true);
    record(`tour step ${n}: ${name}`, since(t));
    await shot(page, `tour-${n}`);
    t = performance.now();
  };
  const tourStart = performance.now();
  await page.goto("/welcome");
  await hydrated(page);
  await page.getByRole("button", { name: "Start guided experience" }).click();
  await step(1, "gold book");
  await guide.getByRole("button", { name: "Next", exact: true }).click();
  await step(2, "issue parchi (arrive)");
  await page.locator('[data-tour="create-parchi"]:visible').click();
  await page.getByRole("button", { name: "Load practice job", exact: true }).click();
  await expect(page.locator("#weight")).toHaveValue("62.400");
  await page.locator('button[form="new-job"][type="submit"]').click();
  await step(3, "WhatsApp (after issue)");
  await page.locator('button:visible', { hasText: "✅ Correct" }).last().click();
  await step(4, "live call (after confirm)");
  await expect(page.locator('[data-tour="phone-line"]')).toBeVisible();
  await guide.getByRole("button", { name: /^Skip/ }).click(); // never dial from the check
  await step(5, "return and objection (arrive)");
  await page.locator('[data-tour="begin-return"]:visible').click();
  await page.getByRole("button", { name: "Load practice weights", exact: true }).click();
  await page.locator('[data-tour="return-form"] button[type="submit"]').click();
  const settlement = page.locator('[data-tour="settlement-owner"]:visible');
  await settlement.getByRole("button", { name: "Approve and send to karigar", exact: true }).click();
  await page.getByLabel("Karigar’s four-digit PIN").filter({ visible: true }).fill("2468");
  await page.getByRole("button", { name: "Disagree", exact: true }).click();
  await page.getByRole("textbox", { name: "What is wrong?" }).fill("Please check the dust before reducing my pay.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(guide.getByRole("heading", { name: "One rejection. Settlement blocked." })).toBeVisible();
  record("tour step 5: return + settlement + objection (actions)", since(t));
  await shot(page, "tour-5-blocked");
  await guide.getByRole("button", { name: "Next", exact: true }).click();
  t = performance.now();
  await step(6, "receipt check (arrive)");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await expect(page.getByText("Matches, and the entry is intact")).toBeVisible();
  await guide.getByRole("button", { name: "Next", exact: true }).click();
  await expect(page.getByTestId("tour-finish")).toBeVisible();
  record("tour total", since(tourStart));
  await shot(page, "tour-finish");
  await noStuckSpinner(page);

  const practice = await page.evaluate(() => JSON.parse(sessionStorage.getItem("hgh-jury-session") ?? "{}"));
  t = performance.now();
  await page.goto(`/jobs/${practice.job_id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  record("job page (navigate)", since(t));
  await noStuckSpinner(page);
  await shot(page, "job");
  expect(errors).toEqual([]);
});

test("a karigar's dispute from a second browser reaches the owner's job page without reload", async ({ page, browser }) => {
  test.skip(Boolean(process.env.CHECK_3G), "sync check runs unthrottled");
  const errors = watch(page);
  await page.goto("/welcome");
  await hydrated(page);
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page.locator('[data-tour="gold-book"]')).toBeVisible({ timeout: 60_000 });
  const practice = await page.evaluate(() => JSON.parse(sessionStorage.getItem("hgh-jury-session") ?? "{}"));
  const ticket = page.waitForResponse(r => r.url().includes("/api/stream/ticket") && r.ok());
  const stream = page.waitForResponse(r => r.url().includes("/api/stream/live"), { timeout: 20_000 }).catch(() => null);
  await page.goto(`/jobs/${practice.job_id}`);
  await ticket;
  await stream; // headers arrive when the live stream opens
  let reloads = 0;
  page.on("framenavigated", f => { if (f === page.mainFrame()) reloads++; });
  const worker = await browser.newContext({ viewport: { width: 390, height: 844 } });
  try {
    const phone = await worker.newPage();
    await phone.addInitScript(() => { localStorage.setItem("hgh-welcome-seen", "1"); localStorage.setItem("hgh-lang", "en"); });
    await phone.goto(new URL(practice.parchi_url, "https://x.invalid").pathname);
    const text = `Weight check ${Date.now() % 100000}`;
    await phone.getByRole("button", { name: "Something's wrong", exact: true }).click();
    await phone.getByRole("textbox", { name: "What is wrong?" }).fill(text);
    const t = performance.now();
    await phone.getByRole("button", { name: "Send", exact: true }).click();
    await expect(page.getByText(text, { exact: false }).first()).toBeVisible({ timeout: 10_000 });
    const ms = since(t);
    record("dispute → owner page (no reload)", ms);
    await shot(page, "dispute-arrived");
    expect(reloads).toBe(0);
    expect(ms, "dispute should arrive within 2 s").toBeLessThan(2000);
  } finally {
    await worker.close();
  }
  expect(errors).toEqual([]);
});
