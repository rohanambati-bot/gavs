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

test("Fast 3G: shop header is visible within 2 s and the demo poster loads", async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
  await page.goto("/", { waitUntil: "commit" });
  const t0 = Date.now();
  await page.getByRole("banner").getByText("Har Gram Hisab", { exact: true }).waitFor({ state: "visible", timeout: 15000 });
  const seen = Date.now() - t0;
  console.log(`shop header visible ${seen} ms after the first byte`);
  expect(seen).toBeLessThan(2000);
  // Not blocking: how long the real poster takes on the same link.
  await page.waitForFunction(() => performance.getEntriesByType("resource").some((e) => e.name.includes("quick-en.jpg") && (e as PerformanceResourceTiming).responseEnd > 0), undefined, { timeout: 20000 });
  console.log(`real poster ready ${Date.now() - t0} ms`);
});

test("the Quick and Full toggle: Quick is the default, Full is ready for English", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Quick intro" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Full story" })).toBeEnabled();
});

test("Fast 3G: welcome fires load before fetching optional media and regional picker fonts", async ({ page, context }) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  await cdp.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 150,
    downloadThroughput: 200 * 1024,
    uploadThroughput: 750 * 1024 / 8,
    connectionType: "cellular3g",
  });
  const videoRequests: string[] = [];
  page.on("request", request => {
    if (/\.(mp4|webm)$/.test(new URL(request.url()).pathname)) videoRequests.push(request.url());
  });
  await page.goto("/welcome", { waitUntil: "load" });
  const load = await page.evaluate(() =>
    (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming).loadEventEnd);
  expect(load).toBeGreaterThan(0);
  expect(load).toBeLessThan(4500);
  await expect(page.locator("video")).toHaveAttribute("preload", "none");
  await expect(page.locator("video")).toHaveAttribute("poster", /impact-en\.jpg$/);
  await expect(page.locator("video track")).toHaveAttribute("src", /impact-en\.vtt$/);
  await page.waitForFunction(() => performance.getEntriesByType("resource").some(entry => entry.name.endsWith("/impact-en.jpg")));
  const earlyOptionalRequests = await page.evaluate((loadTime) => performance.getEntriesByType("resource")
    .filter(entry => /impact-en\.(jpg|vtt)$|\/fonts\/notosans/.test(entry.name) && entry.startTime < loadTime)
    .map(entry => new URL(entry.name).pathname), load);
  expect(earlyOptionalRequests).toEqual([]);
  expect(videoRequests).toEqual([]);
  console.log(`welcome load fired after ${Math.round(load)} ms`);
});
