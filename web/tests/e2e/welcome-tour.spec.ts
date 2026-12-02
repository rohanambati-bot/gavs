import { type Page, expect, test } from "@playwright/test";
import { PASSCODE, resetDemo } from "./helpers";

test.beforeAll(async ({ request }) => {
  await resetDemo(request);
});

const WORDS = {
  en: { welcome: "Welcome to Har Gram Hisab", tour: "Take the guided tour", next: "Next", finish: "Finish", first: "Create a job", last: "Verify the log" },
  kn: { welcome: "ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್‌ಗೆ ಸ್ವಾಗತ", tour: "ಮಾರ್ಗದರ್ಶಿ ಟೂರ್ ಮಾಡಿ", next: "ಮುಂದೆ", finish: "ಮುಗಿಸಿ", first: "ಕೆಲಸ ರಚಿಸಿ", last: "ದಾಖಲೆ ಪರಿಶೀಲಿಸಿ" },
} as const;

async function walk(page: Page, lang: keyof typeof WORDS) {
  const w = WORDS[lang];
  await page.goto("/login");
  const welcome = page.getByRole("dialog");
  await expect(welcome).toBeVisible();
  if (lang !== "en") await welcome.getByRole("button", { name: "ಕನ್ನಡ" }).click();
  await expect(page.getByRole("dialog", { name: w.welcome })).toBeVisible();
  await expect(page.locator("video")).toHaveCount(0); // nothing plays before a click
  await page.getByRole("button", { name: w.tour }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByLabel(lang === "en" ? "Passcode" : "ಪಾಸ್‌ಕೋಡ್").fill(PASSCODE);
  await page.locator("form button[type=submit]").click();
  const tour = page.getByRole("dialog", { name: w.first });
  await expect(tour).toBeVisible();
  await expect(page).toHaveURL(/\/jobs\/new/);
  await expect(page.locator('[data-tour="new-job"]')).toBeVisible();
  for (let n = 0; n < 5; n++) await page.getByRole("button", { name: w.next, exact: true }).click();
  await expect(page.getByRole("dialog", { name: w.last })).toBeVisible();
  await expect(page).toHaveURL(/\/ledger/);
  await page.getByRole("button", { name: w.finish }).click();
  await expect(page.getByRole("dialog", { name: w.last })).toHaveCount(0);
}

for (const lang of ["en", "kn"] as const) {
  test(`welcome screen to the end of the tour in ${lang}`, async ({ page }) => {
    await walk(page, lang);
  });
}

test("the welcome shows once, and the ? button brings it back", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Skip" }).click();
  await page.reload();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Help and tour" }).click();
  await expect(page.getByRole("dialog", { name: "Welcome to Har Gram Hisab" })).toBeVisible();
});

test("the video only appears after a click and says so when the file is missing", async ({ page }) => {
  await page.route("**/intro/*.mp4", (r) => r.fulfill({ status: 404 }));
  await page.goto("/login");
  await expect(page.locator("video")).toHaveCount(0);
  await page.getByRole("button", { name: "Watch 25-second intro" }).click();
  await expect(page.getByText("The intro video is not ready yet")).toBeVisible();
});
