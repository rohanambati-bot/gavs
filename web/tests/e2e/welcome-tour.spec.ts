import { expect, test } from "@playwright/test";

const LANGS = [
  { name: "English", code: "en", tour: "Start guided tour", skip: "Skip to app" },
  { name: "ಕನ್ನಡ", code: "kn", tour: "ಮಾರ್ಗದರ್ಶಿ ಟೂರ್ ಆರಂಭಿಸಿ", skip: "ಆ್ಯಪ್‌ಗೆ ಹೋಗಿ" },
  { name: "हिंदी", code: "hi", tour: "गाइडेड टूर शुरू करें", skip: "ऐप पर जाएँ" },
  { name: "తెలుగు", code: "te", tour: "గైడెడ్ టూర్ ప్రారంభించండి", skip: "యాప్‌కు వెళ్లండి" },
];

test("welcome: language row, square video that waits for a tap, tour button, skip", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto("/login");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  // Everything is on screen at once on a small phone: no scrolling inside the dialog.
  const fits = await dialog.evaluate((el) => el.scrollHeight <= el.clientHeight);
  expect(fits).toBe(true);

  const video = dialog.locator("video");
  const box = await video.boundingBox();
  expect(Math.abs(box!.width - box!.height)).toBeLessThan(2); // 1:1
  expect(await video.getAttribute("autoplay")).toBeNull();
  expect(await video.getAttribute("preload")).toBe("metadata");
  expect(await video.evaluate((v: HTMLVideoElement) => v.paused)).toBe(true);
  await expect(dialog.getByText("WhatsApp simulator", { exact: false })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Try jury demo", exact: true })).toBeVisible();

  for (const l of LANGS) {
    await dialog.getByRole("button", { name: l.name, exact: true }).click();
    await expect(dialog.getByRole("button", { name: l.tour })).toBeVisible();
    await expect(dialog.getByRole("button", { name: l.skip })).toBeVisible();
    await expect(video.locator("source").first()).toHaveAttribute("src", `/intro/quick-${l.code}.mp4`);
    await expect(video.locator("track")).toHaveAttribute("src", `/intro/quick-${l.code}.vtt`);
    await expect(page.locator("html")).toHaveAttribute("lang", l.code);
  }
});

test("the tour starts after the demo login and walks six real screens", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Start guided tour" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0); // the welcome closes; the tour waits for the login
  await page.getByTestId("login-mode").click();
  await page.getByLabel("Shop ID").fill("shop_sharma");
  await page.getByLabel("Passcode").fill("2026");
  await page.getByRole("button", { name: "Open" }).click();
  const card = page.getByRole("dialog", { name: "Create a job" });
  await expect(card).toBeVisible();
  await expect(card.getByText("Step 1 of 6")).toBeVisible();
  await expect(page).toHaveURL(/\/jobs\/new$/);
  for (const title of ["The karigar's parchi link", "The keypad helpline", "Return and loss check", "Payments", "Verify the log"]) {
    await page.getByRole("button", { name: "Next" }).click();
    await expect(page.getByRole("dialog", { name: title })).toBeVisible();
  }
  await expect(page).toHaveURL(/\/ledger$/);
  await page.getByRole("button", { name: "Finish" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("the welcome is shown once and the language choice is remembered", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "ಕನ್ನಡ", exact: true }).click();
  await page.getByRole("button", { name: "ಆ್ಯಪ್‌ಗೆ ಹೋಗಿ" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("dialog")).toHaveCount(0); // shown once
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ನಿಮ್ಮ ಬಹಿ ತೆರೆಯಿರಿ"); // language kept
});

test("the ? button brings the welcome back", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Skip to app" }).click();
  await page.getByRole("button", { name: "Help and tour" }).click();
  await expect(page.getByRole("dialog", { name: "Welcome to Har Gram Hisab" })).toBeVisible();
});

test("a live shop opens directly to sign-in and keeps the general help video", async ({ page }) => {
  await page.route("**/api/health", (route) => route.fulfill({ json: { ok: true, demo: false } }));
  await page.goto("/login?next=%2Fjobs");
  await expect(page.getByLabel("Shop ID")).toBeVisible();
  await expect(page.getByRole("main").locator("..")).toHaveCSS("display", "grid");
  await expect(page.getByLabel("Shop ID")).toHaveValue("");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Help", exact: true }).click();
  const help = page.getByRole("dialog", { name: "Welcome to Har Gram Hisab" });
  await expect(help.getByRole("button", { name: "Play intro video" })).toBeVisible();
  await expect(help.getByRole("button", { name: "Start guided tour" })).toHaveCount(0);
  await expect(page.getByText("Demo shop:", { exact: false })).toHaveCount(0);
});

test("a missing video says so instead of showing a dead player", async ({ page }) => {
  await page.route("**/intro/*", (r) => r.fulfill({ status: 404 }));
  await page.goto("/login");
  await page.getByRole("button", { name: "Play intro video" }).click();
  await expect(page.getByText("The intro video is not ready yet")).toBeVisible();
});
