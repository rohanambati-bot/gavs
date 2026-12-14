import { expect, test } from "@playwright/test";
import { login, skipWelcome } from "./helpers";

test("jury entry leads to a fresh isolated guided shop and waits for the date negotiation", async ({ page }) => {
  await skipWelcome(page);
  await page.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
  await page.goto("/login");
  await expect(page.getByRole("link", { name: "Try jury demo" })).toHaveAttribute("href", "/login?next=/jury");
  await login(page);
  await page.getByRole("link", { name: "Try jury demo" }).click();
  await expect(page.getByRole("heading", { name: "Hear the job. Challenge a deduction. Check the record." })).toBeVisible();
  await expect(page.getByRole("link", { name: /Open browser phone/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Start a fresh demonstration" }).click();
  const workerLink = page.getByRole("link", { name: /Open karigar's receipt/ });
  await expect(workerLink).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("jury-guide.png"), fullPage: true });
  const href = await workerLink.getAttribute("href");
  const jobLink = await page.getByRole("link", { name: "Open owner's job" }).getAttribute("href");
  const jobId = jobLink!.split("/").pop();
  const original = (await (await page.request.get(`/api/jobs/${jobId}`)).json()).state;
  const token = href!.split("/").pop();
  expect((await page.request.post(`/api/p/${token}/confirm`, { data: { version_seq: original.version_seq } })).ok()).toBeTruthy();
  await expect(page.getByRole("button", { name: "Ring browser phone" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Enter the reference return" })).toBeDisabled();
  const phone = await page.context().newPage();
  try {
    await skipWelcome(phone);
    const phoneUrl = await page.getByRole("link", { name: /Open browser phone/ }).getAttribute("href");
    await phone.goto(phoneUrl!);
    await page.getByRole("button", { name: "Ring browser phone" }).click();
    await phone.getByRole("button", { name: "Answer", exact: true }).click();
    const line = (key: string) => phone.locator(`[data-testid=keypad-lines] [data-key="${key}"]`).first();
    const press = async (keys: string) => {
      for (const key of keys) await phone.locator(`button[data-dtmf="${key}"]`).click();
    };
    await expect(line("lang_option")).toBeVisible();
    await press("1");
    await expect(line("confirm_identity")).toBeVisible();
    await press("1");
    await expect(line("enter_pin")).toBeVisible();
    await press("2468#");
    await phone.getByRole("button", { name: "Two more days", exact: true }).click();
    await phone.getByRole("button", { name: "Yes, that's right", exact: true }).click();
    await expect(page.getByText("asks to move the date", { exact: false })).toBeVisible();
    expect((await (await page.request.get(`/api/jobs/${jobId}`)).json()).due_date).toBe(original.due_date);
    await expect(page.getByRole("button", { name: "Enter the reference return" })).toBeDisabled();
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByRole("button", { name: "Enter the reference return" })).toBeEnabled();
  } finally {
    await phone.close();
  }
  const firstShop = (await (await page.request.get("/api/auth/me")).json()).shop_id;
  await page.getByRole("button", { name: "Start a fresh demonstration" }).click();
  await expect.poll(async () => (await (await page.request.get("/api/auth/me")).json()).shop_id).not.toBe(firstShop);
  expect((await page.request.post("/api/demo/reset", { data: {} })).ok()).toBeFalsy();
});
