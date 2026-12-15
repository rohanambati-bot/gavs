import { expect, type Page, test } from "@playwright/test";
import { demoState, PASSCODE, resetDemo } from "./helpers";

// Kannada and Telugu strings are longer: at 360 px wide nothing may scroll sideways and no button text may be clipped.
test.use({ viewport: { width: 360, height: 740 } });

const FONT = { kn: "Noto Sans Kannada", te: "Noto Sans Telugu" } as const;

async function fits(page: Page, what: string) {
  await page.waitForLoadState("networkidle");
  const bad = await page.evaluate(() => {
    const w = document.documentElement.clientWidth;
    const out: string[] = [];
    if (document.documentElement.scrollWidth > w + 1) out.push(`page scrolls sideways (${document.documentElement.scrollWidth} > ${w})`);
    for (const el of document.querySelectorAll<HTMLElement>("button, a, [role=button], select, input")) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0 || el.classList.contains("sr-only")) continue;
      if (el.closest("[role=tablist]")) continue; // the filter chips scroll sideways on purpose
      if (r.right > w + 1 || r.left < -1) out.push(`off screen: ${(el.innerText || el.getAttribute("aria-label") || el.tagName).slice(0, 40)}`);
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow !== "visible") out.push(`clipped: ${el.tagName} ${(el.innerText || el.getAttribute("placeholder") || el.className).slice(0, 60)}`);
    }
    return out;
  });
  expect(bad, what).toEqual([]);
}

async function usesFont(page: Page, lang: "kn" | "te") {
  const family = await page.evaluate(() => getComputedStyle(document.body).fontFamily + "|" + getComputedStyle(document.querySelector("h1,h2,p,button") ?? document.body).fontFamily);
  expect(family, "the script's Noto font is in the stack").toContain(FONT[lang]);
}

for (const lang of ["kn", "te"] as const) {
  test(`${lang}: welcome, login, owner and karigar screens fit at 360 px`, async ({ page, request }) => {
    await resetDemo(request);
    const state = await demoState(request);
    await page.addInitScript((l) => window.localStorage.setItem("hgh-lang", l), lang);
    // the welcome overlay (first visit)
    await page.goto("/");
    await expect(page.getByRole("dialog")).toBeVisible();
    await fits(page, `${lang} welcome`);
    await usesFont(page, lang);
    await page.screenshot({ path: `test-results/lang-${lang}-welcome.png` });
    await page.addInitScript(() => window.localStorage.setItem("hgh-welcome-seen", "1"));
    // karigar pages
    await page.goto(state.ramesh_portal_url.replace(/^https?:\/\/[^/]+/, ""));
    await expect(page.locator("h1")).toBeVisible();
    await fits(page, `${lang} karigar home`);
    await page.screenshot({ path: `test-results/lang-${lang}-karigar.png` });
    await page.locator('a[href*="/p/"]').first().click();
    await expect(page.getByText(lang === "kn" ? "ಡಿಜಿಟಲ್ ಪರ್ಚಿ" : "డిజిటల్ పర్చీ").first()).toBeVisible();
    await fits(page, `${lang} parchi`);
    await page.screenshot({ path: `test-results/lang-${lang}-parchi.png` });
    await page.goto("/check?code=3DEF-33F7");
    await fits(page, `${lang} check`);
    // owner screens
    await page.goto("/login");
    await fits(page, `${lang} login`);
    await page.getByTestId("login-mode").click();
    await page.locator("#shop").fill("shop_sharma");
    await page.locator("#passcode, input[type=password]").first().fill(PASSCODE);
    await page.locator("form button[type=submit], form button").first().click();
    await expect(page).toHaveURL(/\/$/);
    for (const path of ["/", "/jobs", "/karigars", "/ledger", "/settings", "/jobs/new"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await fits(page, `${lang} ${path}`);
      if (path === "/") await page.screenshot({ path: `test-results/lang-${lang}-today.png` });
    }
  });
}
