import evidence from "../../public/evidence/submission.json";
import { expect, test } from "@playwright/test";

test.use({ viewport: { width: 375, height: 667 } });

test("public introduction stays readable without login or a blocking welcome dialog", async ({ page }) => {
  const bootstraps: string[] = [];
  page.on("request", (request) => { if (request.url().includes("/api/demo/jury/enter")) bootstraps.push(request.method()); });
  await page.goto("/jury?guided=1");
  await expect(page).toHaveURL(/\/welcome$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Digitizing Gold, Preserving Trust");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start guided experience" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await page.locator("video").evaluate((video: HTMLVideoElement) => video.autoplay || !video.paused)).toBe(false);
  expect(bootstraps).toEqual([]);
  await page.getByRole("combobox").selectOption("kn");
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ಚಿನ್ನದ ಡಿಜಿಟಲ್ ಲೆಕ್ಕ, ಉಳಿಯುವ ನಂಬಿಕೆ");
  await page.getByRole("combobox").selectOption("en");
  await page.getByRole("link", { name: "Why we're different", exact: true }).first().click();
  await expect(page).toHaveURL(/\/why$/);
  await expect(page.getByRole("heading", { name: "Private links carry access" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Start guided experience" }).click();
  await expect(page).toHaveURL(/\/jury\?guided=1$/);
  const story = page.getByTestId("jury-story");
  await expect(story.getByRole("heading", { name: "1. A conversation the karigar can use" })).toBeVisible();
  await expect(story.frameLocator("iframe").getByRole("button", { name: "✅ Correct", exact: true })).toBeVisible();
  await page.reload();
  await expect(story.getByRole("heading", { name: "1. A conversation the karigar can use" })).toBeVisible();
  expect(bootstraps).toEqual(["POST"]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("both English films play from the public page and provide captions", async ({ page, request }) => {
  await page.goto("/welcome");
  for (const [file, duration] of [["impact", 75], ["walkthrough", 300]] as const) {
    await page.getByRole("button", { name: new RegExp(file === "impact" ? "1:15" : "5:00") }).click();
    await expect(page.getByRole("link", { name: "Smaller video for slow connections" }))
      .toHaveAttribute("href", `/jury-media/${file}-en-720p.mp4`);
    if (file === "walkthrough") {
      await expect(page.getByRole("link", { name: `View evidence for ${evidence.verification.total} passing tests.` })).toBeVisible();
      await expect(page.locator("details")).toContainText("732 passing tests");
    }
    const player = page.locator("video");
    await expect(player.locator("source")).toHaveAttribute("src", `/jury-media/${file}-en.mp4`);
    await expect(player.locator("track")).toHaveAttribute("default", "");
    await expect(player.locator("track")).toHaveAttribute("src", `/jury-media/${file}-en.vtt`);
    const captions = await request.get(`/jury-media/${file}-en.vtt`);
    expect(captions.ok()).toBe(true);
    expect(await captions.text()).toMatch(/^WEBVTT/);
    expect(await player.evaluate((element: HTMLVideoElement) => element.paused)).toBe(true);
    await player.evaluate(async (element: HTMLVideoElement) => {
      element.muted = true;
      await element.play();
    });
    await expect.poll(() => player.evaluate((element: HTMLVideoElement) => element.currentTime)).toBeGreaterThan(0);
    expect(await player.evaluate((element: HTMLVideoElement) => element.duration)).toBeCloseTo(duration, 0);
    expect(await player.evaluate((element: HTMLVideoElement) => element.error)).toBeNull();
  }
});
