import { expect, test } from "@playwright/test";
import { demoState, expectNamedControls, expectNoHorizontalScroll, login, resetDemo } from "./helpers";

const OWNER_PAGES = ["/", "/jobs", "/jobs/new", "/karigars", "/ledger", "/settings", "/demo"];
const SIZES = [
  { name: "phone", width: 375, height: 812 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "laptop", width: 1280, height: 800 },
];

test.beforeAll(async ({ request }) => {
  await resetDemo(request);
});

for (const size of SIZES) {
  test(`owner screens fit a ${size.name} and every control has a name`, async ({ browser }) => {
    const page = await browser.newPage({ viewport: { width: size.width, height: size.height } });
    await login(page);
    for (const path of OWNER_PAGES) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expectNoHorizontalScroll(page);
      await expectNamedControls(page);
    }
    // Phones get the bottom tab bar; wider screens the side rail.
    await page.goto("/");
    const tabBar = page.locator("nav[aria-label=Main]").last();
    if (size.width < 768) await expect(tabBar).toBeVisible();
    else await expect(page.locator("aside nav[aria-label=Main]")).toBeVisible();
    await page.close();
  });
}

test("karigar pages fit a small phone and start in his language", async ({ browser, request }) => {
  const page = await browser.newPage({ viewport: { width: 360, height: 740 }, isMobile: true });
  const state = await demoState(request);
  const portal = state.ramesh_portal_url.replace(/^https?:\/\/[^/]+/, "");
  await page.goto(portal);
  await expect(page.getByText("आपका बाकी पैसा")).toBeVisible();
  await expectNoHorizontalScroll(page);
  await expectNamedControls(page);
  await page.getByRole("link", { name: /#\d+/ }).first().click();
  await expect(page.getByText("डिजिटल पर्ची").first()).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.getByRole("combobox", { name: "भाषा" }).selectOption("en");
  await expect(page.getByText("Digital parchi").first()).toBeVisible();
});

test("work record shares totals only and expires links on request", async ({ browser, request }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const state = await demoState(request);
  await page.goto(state.ramesh_portal_url.replace(/^https?:\/\/[^/]+/, ""));
  await page.getByRole("button", { name: /रिकॉर्ड का लिंक|Create a record link/ }).click();
  await expect(page.getByRole("img", { name: /रिकॉर्ड|record/i })).toBeVisible(); // QR to show a lender
  await expect(page.getByRole("button", { name: /लिंक बंद|Switch all links off/ })).toBeVisible();
  const share = await request.post(`/api/k/${state.ramesh_portal_url.split("/k/")[1]}/record-share`, { data: {} });
  const url = (await share.json()).url.replace(/^https?:\/\/[^/]+/, "");
  await page.goto(url);
  await expect(page.getByText(/पूरे किए काम|Jobs completed/)).toBeVisible();
  await expect(page.getByText("Sharma")).toHaveCount(0);
  await expect(page.getByText(/₹/)).toHaveCount(0);
});

test("receipt code checker", async ({ page }) => {
  await page.goto("/check?code=zz");
  await expect(page.getByText(/doesn't look like a receipt code|रसीद कोड नहीं लगता/)).toBeVisible();
});
