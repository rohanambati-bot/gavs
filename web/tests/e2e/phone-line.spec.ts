import { expect, test } from "@playwright/test";
import { skipWelcome } from "./helpers";

test("outbound practice form normalizes the number, requires consent, and makes the simulator primary at the cap", async ({ page }) => {
  await skipWelcome(page);
  await page.goto("/welcome");
  let unblock!: () => void;
  const pause = new Promise<void>(resolve => { unblock = resolve; });
  await page.route("**/api/auth/me", async route => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    return route.fulfill({ response, json: { ...await response.json(), live_phone: true } });
  });
  let readinessCalled = false;
  await page.route("**/api/ready", async route => {
    await route.fulfill({ json: { ok: true } });
  });
  let submitCount = 0;
  await page.route("**/api/demo/phone-line", async route => {
    if (route.request().method() === "GET") {
      readinessCalled = true;
      await pause;
      return route.fulfill({ json: { pin: "4412", reason: null, simulator: "/phone/mock", status: "idle" } });
    }
    submitCount++;
    expect(route.request().postDataJSON()).toMatchObject({ phone: "+919876543210", language: "te", consent: true });
    return route.fulfill({
      status: 409, json: { error: { code: "number_cap" } },
    });
  });
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page).toHaveURL("/");
  const card = page.getByRole("region", { name: "Let our AI call you", exact: true });
  await expect.poll(() => readinessCalled).toBe(true);
  await expect(card.getByRole("button", { name: "Call me" })).toHaveCount(0);
  unblock();
  await expect(card.getByText("Line ready")).toBeVisible();
  await expect(card.getByText("4412")).toBeVisible();
  await card.getByLabel("Your mobile number").fill("(+91) 98765-43210");
  await expect(card.getByText("We'll call +91 98765 43210")).toBeVisible();
  await card.getByLabel("Call language").selectOption("te");
  const submit = card.getByRole("button", { name: "Call me" });
  await expect(submit).toBeDisabled();
  const secondary = card.getByRole("link", { name: "Can't take a call right now? Try it in the browser" });
  await expect(secondary).toHaveAttribute("href", "/phone/mock");
  await card.getByRole("checkbox").check();
  await submit.click();
  await expect(card.getByText("This number has already been called today.")).toBeVisible();
  await expect(submit).toHaveCount(0);
  await expect(card.getByRole("link", { name: "Try it in the browser", exact: true })).toBeVisible();
  expect(submitCount).toBe(1);
});

test("with live calling off the practice dashboard puts the browser simulator first", async ({ page }) => {
  await skipWelcome(page);
  const requests: string[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/telephony/vobiz/") ||
        (path === "/api/demo/phone-line" && request.method() === "POST")) requests.push(path);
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
  const card = page.getByRole("region", { name: "Let our AI call you", exact: true });
  await expect(card.getByText("Live calls are paused; try it in the browser.")).toBeVisible();
  await expect(card.getByRole("link", { name: "Try it in the browser" })).toHaveAttribute("href", /^\/phone\//);
  await expect(card.getByLabel("Your mobile number")).toHaveCount(0);
  expect(requests).toEqual([]);
});
