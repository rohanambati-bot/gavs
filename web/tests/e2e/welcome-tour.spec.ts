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

  for (const l of LANGS) {
    await dialog.getByRole("button", { name: l.name, exact: true }).click();
    await expect(dialog.getByRole("button", { name: l.tour })).toBeVisible();
    await expect(dialog.getByRole("button", { name: l.skip })).toBeVisible();
    await expect(video.locator("source").first()).toHaveAttribute("src", `/intro/intro-${l.code}.mp4`);
    await expect(video.locator("track")).toHaveAttribute("src", `/intro/intro-${l.code}.vtt`);
    await expect(page.locator("html")).toHaveAttribute("lang", l.code);
  }
});

test("the tour button says the tour is coming, and the choice is remembered", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "ಕನ್ನಡ", exact: true }).click();
  await page.getByRole("button", { name: "ಮಾರ್ಗದರ್ಶಿ ಟೂರ್ ಆರಂಭಿಸಿ" }).click();
  await expect(page.getByText("ಮಾರ್ಗದರ್ಶಿ ಟೂರ್ ಶೀಘ್ರದಲ್ಲೇ ಬರಲಿದೆ.")).toBeVisible();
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

test("a missing video says so instead of showing a dead player", async ({ page }) => {
  await page.route("**/intro/*", (r) => r.fulfill({ status: 404 }));
  await page.goto("/login");
  await page.getByRole("button", { name: "Play intro video" }).click();
  await expect(page.getByText("The intro video is not ready yet")).toBeVisible();
});
