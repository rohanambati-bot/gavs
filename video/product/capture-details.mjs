import {
  chromium,
  expect,
} from "../../web/node_modules/@playwright/test/index.mjs";
const site = "http://localhost:3000";
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({
    viewport: { width: 1600, height: 900 },
  });
  const health = await (await page.request.get(site + "/api/health")).json();
  if (
    !health.demo ||
    health.speech ||
    health.llm ||
    health.whatsapp !== "simulator" ||
    health.telephony !== "browser"
  )
    throw Error("Offline practice shop required");
  await page.goto(site + "/welcome");
  const result = page.waitForResponse((r) =>
    r.url().endsWith("/api/demo/jury/enter"),
  );
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  const practice = await (await result).json();
  await page.waitForURL(site + "/");
  await page.getByRole("link", { name: "New job" }).first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "public/capture/book.png" });
  await page.goto(site + "/jobs/new");
  await page.getByRole("button", { name: "Or type it", exact: true }).click();
  await page
    .getByRole("textbox", { name: "Or type it", exact: true })
    .fill(
      "Ramesh ko 62.400 gram 22 carat haar diya, 8% wastage, 18 tareekh tak",
    );
  await page
    .getByRole("button", { name: "Fill the form", exact: true })
    .click();
  await expect(page.locator('[data-jury-parsed="true"]')).toBeVisible();
  await page.locator("#karigar").selectOption(practice.karigar_id);
  await page.locator("#labour").fill("25000");
  await page.locator("#due").fill("2026-12-18");
  await page.locator("#labour").blur();
  await page.screenshot({ path: "public/capture/draft.png" });
} finally {
  await browser.close();
}
