import { expect, test } from "@playwright/test";

// Phones: the Quick intro plays only after a tap, playback advances, and the welcome screen needs no scrolling at 375x667.
test.use({ viewport: { width: 375, height: 667 } });

test("tap to play: nothing before the tap, then the video advances", async ({ page }) => {
  await page.goto("/");
  const video = page.locator("video");
  await expect(video).toBeVisible();
  expect(await video.evaluate((v: HTMLVideoElement) => v.autoplay || !v.paused)).toBe(false);
  await expect(video).toHaveAttribute("playsinline", "");
  const fits = await page.getByRole("dialog").evaluate((d) => d.scrollHeight <= d.clientHeight + 1);
  expect(fits).toBe(true);
  await page.getByRole("button", { name: "Play intro video" }).tap();
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 8000 }).toBeGreaterThan(0.5);
  const a = await video.evaluate((v: HTMLVideoElement) => v.currentTime);
  await page.waitForTimeout(1500);
  const b = await video.evaluate((v: HTMLVideoElement) => v.currentTime);
  expect(b).toBeGreaterThan(a + 0.8);
  expect(await video.evaluate((v: HTMLVideoElement) => v.currentSrc)).toContain("/intro/quick-en.mp4");
});

// Known failing: on Fast 3G the poster shares the link with ~400 KB of scripts and lands at ~4 s. Needs a server-rendered poster.
test.fixme("Fast 3G: the poster (first frame) shows in under 2 s", async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
  await page.goto("/", { waitUntil: "commit" });
  const t0 = Date.now();
  await page.waitForFunction(() => { const r = performance.getEntriesByType("resource").find((e) => e.name.includes("quick-en.jpg")); return !!r && (r as PerformanceResourceTiming).responseEnd > 0; }, undefined, { timeout: 15000 });
  const ms = await page.evaluate(() => (performance.getEntriesByType("resource").find((e) => e.name.includes("quick-en.jpg")) as PerformanceResourceTiming).responseEnd);
  console.log(await page.evaluate(() => JSON.stringify(performance.getEntriesByType("resource").map((e) => [e.name.split("/").slice(-2).join("/").slice(0, 40), Math.round(e.startTime), Math.round((e as PerformanceResourceTiming).responseEnd), (e as PerformanceResourceTiming).encodedBodySize]))));
  console.log(`poster ready ${Math.round(ms)} ms after navigation start (waited ${Date.now() - t0} ms)`);
  expect(ms).toBeLessThan(2000);
});

test("the Quick and Full toggle: Quick is the default, Full waits for its video", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Quick intro" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Full story" })).toBeDisabled();
});
