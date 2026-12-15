import { type APIRequestContext, type Page, expect } from "@playwright/test";

export const PASSCODE = "2026";

/** Every visitor sees the welcome overlay once; these tests are about the screens behind it. */
export async function skipWelcome(page: Page) {
  await page.addInitScript(() => window.localStorage.setItem("hgh-welcome-seen", "1"));
}

export async function login(page: Page) {
  await skipWelcome(page);
  await page.goto("/login");
  await page.getByTestId("login-mode").click();
  await page.getByLabel("Shop ID").fill("shop_sharma");
  await page.getByLabel("Passcode").fill(PASSCODE);
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page).toHaveURL(/\/$/);
}

export async function ownerRequest(request: APIRequestContext) {
  const r = await request.post("/api/auth/login", { data: { shop_id: "shop_sharma", passcode: PASSCODE } });
  expect(r.ok()).toBeTruthy();
  return request;
}

export async function demoState(request: APIRequestContext) {
  await ownerRequest(request);
  return (await request.get("/api/demo/state")).json();
}

export async function resetDemo(request: APIRequestContext) {
  await ownerRequest(request);
  const reset = await request.post("/api/demo/reset", { data: {} });
  expect(reset.ok()).toBeTruthy();
}

/** No element pushes the page wider than the screen. */
export async function expectNoHorizontalScroll(page: Page) {
  const { scroll, width, offenders } = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    return {
      scroll: document.documentElement.scrollWidth, width: vw,
      offenders: Array.from(document.querySelectorAll("body *"))
        .filter((e) => e.getBoundingClientRect().right > vw + 1)
        .slice(0, 3).map((e) => `${e.tagName}.${String((e as HTMLElement).className).slice(0, 70)}`),
    };
  });
  expect(scroll, `${page.url()} is wider than the viewport: ${offenders.join(" | ")}`).toBeLessThanOrEqual(width + 1);
}

/** Every button and link can be named by a screen reader. */
export async function expectNamedControls(page: Page) {
  const unnamed = await page.evaluate(() => {
    const els = Array.from(document.querySelectorAll("button, a[href], [role=button]")) as HTMLElement[];
    return els.filter((el) => {
      if (el.getAttribute("aria-hidden") === "true" || el.tabIndex === -1) return false;
      const label = (el.getAttribute("aria-label") || el.textContent || el.getAttribute("title") || "").trim();
      return !label;
    }).map((el) => el.outerHTML.slice(0, 120));
  });
  expect(unnamed, "controls without an accessible name").toEqual([]);
}
