import { expect, test, type Page } from "@playwright/test";
import { expectNoHorizontalScroll } from "./helpers";

// M4: the demo header flips between the owner's dashboard and a karigar's own home. Same live record, both sides.
// A per-test address for the workspace rate limit, on the entry calls only: a header on every request would make the
// browser preflight the live stream (which production never does) and hide the 2 s live path behind polling.
test.beforeEach(async ({ context }, info) => {
  await context.route("**/api/demo/jury/**", (route) => route.continue({
    headers: { ...route.request().headers(), "x-forwarded-for": `198.51.100.${1 + (info.line * 7 + Date.now()) % 250}` } }));
});

async function demoShop(page: Page) {
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page.locator('[data-tour="gold-book"]:visible')).toBeVisible();
}

const visible = (page: Page, id: string) => page.locator(`[data-testid="${id}"]:visible`);

test("owner and karigar homes show the same shop, and each side's change reaches the other within 2 s", async ({ page, context }) => {
  await demoShop(page);
  // Owner home: the richer practice shop.
  await expect(visible(page, "needs-overdue")).toContainText("1");
  await expect(visible(page, "karigars-out").getByRole("link", { name: /Ramesh|Salim|Bapi|Dilip/ })).toHaveCount(4);

  // Karigar view: Ramesh's own home in a second tab (same browser, so the owner tab stays open beside it).
  await visible(page, "role-switch").getByRole("button", { name: "Karigar view" }).click();
  await expect(page).toHaveURL(/\/k\//);
  const worker = page;
  const owner = await context.newPage();
  await owner.goto("/");
  await expect(visible(owner, "needs-approvals")).toBeVisible();

  await expect(visible(worker, "role-switch").getByRole("combobox")).toHaveValue(/.+/);
  await expect(visible(worker, "karigar-rate")).toContainText("Demo fixture");
  await expect(visible(worker, "karigar-rate")).toContainText("Not a live market price");
  await expect(visible(worker, "deadline-calendar").locator("li")).toHaveCount(14);
  await expect(visible(worker, "karigar-past-work").getByRole("link")).toHaveCount(1);
  const job = visible(worker, "karigar-job").first();
  await expect(job).toContainText("22K");

  // Karigar confirms with one tap → the owner's approvals count drops without a reload.
  const count = visible(owner, "needs-approvals").getByTestId("needs-count");
  const before = Number(await count.textContent());
  await job.getByRole("button", { name: "It's correct" }).click();
  await expect(job.locator("p[aria-live]")).toHaveText("Confirmed");
  await expect(count).toHaveText(String(before - 1), { timeout: 2_000 });

  // Karigar asks for more days → the request appears on the owner's home.
  await job.getByRole("button", { name: "More days" }).click();
  await job.getByRole("button", { name: "+2 days" }).click();
  await expect(job.locator("p[aria-live]")).toHaveText("Request sent to the shop");
  const approve = owner.getByRole("button", { name: "Approve", exact: true }).filter({ visible: true }).first();
  await expect(approve).toBeVisible({ timeout: 2_000 });
  await expect(count).toHaveText(String(before), { timeout: 2_000 });

  // Owner approves → the karigar's due date moves without a reload.
  const due = job.locator("p").nth(1);
  const oldDue = await due.textContent();
  await approve.click();
  await expect(due).not.toHaveText(oldDue ?? "", { timeout: 2_000 });

  // And back to the owner view from the karigar side.
  await visible(worker, "role-switch").getByRole("link", { name: "Owner view" }).click();
  await expect(worker.locator('[data-tour="gold-book"]:visible')).toBeVisible();
});

test("both homes fit 360 px in all four languages, and the picker opens another karigar", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await demoShop(page);
  for (const lang of ["en", "hi", "kn", "te"]) {
    await page.evaluate((l) => window.localStorage.setItem("hgh-lang", l), lang);
    await page.goto("/");
    await expect(visible(page, "needs-you")).toBeVisible();
    await expectNoHorizontalScroll(page);
  }
  await page.evaluate(() => window.localStorage.setItem("hgh-lang", "en"));
  await page.goto("/");
  await visible(page, "role-switch").getByRole("combobox").selectOption({ label: "Dilip" });
  await expect(page).toHaveURL(/\/k\//);
  await expect(visible(page, "deadline-calendar")).toContainText("2 overdue".replace("2", "1"));
  for (const lang of ["en", "hi", "kn", "te"]) {
    await page.evaluate((l) => window.localStorage.setItem("hgh-lang", l), lang);
    await page.reload();
    await expect(visible(page, "karigar-active-jobs")).toBeVisible();
    await expectNoHorizontalScroll(page);
  }
});
