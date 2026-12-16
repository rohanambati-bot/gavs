import { expect, test } from "@playwright/test";
import { skipWelcome } from "./helpers";

test("practice phone card checks readiness, displays a code, and falls back at the call cap", async ({ page }) => {
  await page.route("**/api/auth/me", async route => {
    const response = await route.fetch();
    if (!response.ok()) {
      await route.fulfill({ response });
      return;
    }
    await route.fulfill({ response, json: { ...await response.json(), live_phone: true } });
  });
  await skipWelcome(page);
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page).toHaveURL("/");
  let unblock!: () => void;
  const pause = new Promise<void>(resolve => { unblock = resolve; });
  let readinessCalled = false;
  const phone = "+12025550113";
  await page.route("**/api/ready", async route => {
    readinessCalled = true;
    await pause;
    await route.fulfill({ json: { ok: true } });
  });
  await page.route("**/api/demo/phone-line", route => route.fulfill({
    json: { number: phone, reason: null, simulator: "/phone/mock", callback_ready: true },
  }));
  await page.route("**/api/demo/phone-line/code", route => route.fulfill({ json: { code: "4412" } }));
  await page.route("**/api/demo/phone-line/callback", route => route.fulfill({
    status: 409, json: { error: { code: "number_cap" } },
  }));
  const card = page.getByRole("region", { name: "Try the phone line", exact: true });
  await page.getByRole("button", { name: "Try the phone line" }).click();
  await expect.poll(() => readinessCalled).toBe(true);
  await expect(card.getByText("Waking up the server, about a minute…")).toBeVisible({ timeout: 5000 });
  await expect(card.getByRole("link", { name: phone })).toHaveCount(0);
  unblock();
  await expect(card.getByText("Line ready")).toBeVisible();
  await expect(card.getByRole("link", { name: phone })).toHaveAttribute("href", `tel:${phone}`);
  await card.getByLabel("Your telephone number").fill("+12025550111");
  await card.getByRole("button", { name: "Get call code" }).click();
  await expect(card.getByText("4412")).toBeVisible();
  await card.getByRole("button", { name: "Call me back" }).click();
  await expect(card.getByRole("alert")).toHaveText("This number has reached its daily call limit.");
  await expect(card.getByRole("link", { name: phone })).toHaveCount(0);
  await expect(card.getByRole("link", { name: "Open browser phone simulation" })).toBeVisible();
});


test("with the carrier switch off the practice dashboard hides the phone-line card", async ({ page }) => {
  await skipWelcome(page);
  const requests: string[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/demo/phone-line") || path.startsWith("/api/telephony/vobiz/")) requests.push(path);
  });
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.locator('[data-tour="gold-book"]')).toBeVisible();
  const me = await page.request.get("/api/auth/me");
  expect(me.ok()).toBeTruthy();
  const session = await me.json();
  expect(session.live_phone).toBeUndefined();
  expect(session.integrations.telephony).toBe("browser");
  expect(session.integrations.whatsapp).toBe("simulator");
  await expect(page.getByRole("button", { name: "Try the phone line" })).toHaveCount(0);
  expect(requests).toEqual([]);
});
