import { expect, test } from "@playwright/test";
import { skipWelcome } from "./helpers";

test("owner pages send a logged-out visitor to the login screen", async ({ page }) => {
  await page.goto("/jobs");
  await expect(page).toHaveURL(/\/login\?next=%2Fjobs/);
  await expect(page.getByRole("heading", { name: "Open your bahi" })).toBeVisible();
});

test("a wrong passcode is refused with a clear message", async ({ page }) => {
  await skipWelcome(page);
  await page.goto("/login");
  await expect(page.getByLabel("Demo user ID")).toHaveValue("demo");
  await page.getByLabel("Passcode").fill("0000");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByText(/shop or passcode is wrong/i)).toBeVisible();
});

test("a made-up parchi link shows nothing", async ({ page }) => {
  await page.goto("/p/this-is-not-a-real-token");
  await expect(page.getByText(/not valid/)).toBeVisible();
});

test("security headers on pages and the API", async ({ request }) => {
  const pageRes = await request.get("/login");
  expect(pageRes.headers()["referrer-policy"]).toBe("no-referrer");
  expect(pageRes.headers()["x-frame-options"]).toBe("DENY");
  expect(pageRes.headers()["x-content-type-options"]).toBe("nosniff");
  expect(pageRes.headers()["x-powered-by"]).toBeUndefined();
  const apiRes = await request.get("/api/today");
  expect(apiRes.status()).toBe(401);
  expect(apiRes.headers()["x-content-type-options"]).toBe("nosniff");
});

test("the login redirect never sends you to another site", async ({ page }) => {  await skipWelcome(page);

  await page.goto("/login?next=//evil.example");
  await page.getByTestId("login-mode").click();
  await page.getByLabel("Shop ID").fill("shop_sharma");
  await page.getByLabel("Passcode").fill("2026");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page).toHaveURL("http://localhost:3100/");
});

test("the public login shows credentials and opens a practice workspace", async ({ page }) => {
  await skipWelcome(page);
  await page.goto("/login");
  await expect(page.getByText("Demo login: creates your own private practice workspace")).toBeVisible();
  await expect(page.getByText("Demo user ID demo · passcode try-hisab")).toBeVisible();
  await page.getByRole("button", { name: "Owner sign-in" }).click();
  await expect(page.getByLabel("Shop ID")).toHaveValue("");
  await expect(page.getByText("Demo user ID demo · passcode try-hisab")).toHaveCount(0);
  await page.getByRole("button", { name: "Back to demo login" }).click();
  await expect(page.getByLabel("Demo user ID")).toHaveValue("demo");
  await page.getByLabel("Passcode").fill("try-hisab");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page).toHaveURL(/\/$/);
  const response = await page.request.get("/api/auth/me");
  expect(response.ok()).toBeTruthy();
  expect((await response.json()).shop_id).toMatch(/^shop_jury_/);
  await page.goto("/settings");
  await expect(page.getByText("Settings are unavailable in a practice workspace.")).toBeVisible();
});
