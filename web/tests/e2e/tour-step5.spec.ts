import { expect, test, type Page } from "@playwright/test";
import type { JobDetail } from "../../lib/types";

// Step 5 must handle every outcome: approve instead of reject, a dropped connection, an already-settled job,
// and step 6 without an objection receipt.
test.beforeEach(async ({ context }, info) => {
  await context.setExtraHTTPHeaders({ "x-forwarded-for": `198.51.100.${1 + info.line % 250}` });
});

async function toCallStep(page: Page) {
  const guide = page.getByTestId("product-tour");
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Start guided experience" }).click();
  await expect(guide).toHaveAttribute("data-stage", "1");
  await guide.getByRole("button", { name: "Next", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "2");
  await page.locator('[data-tour="create-parchi"]:visible').click();
  await page.getByRole("button", { name: "Load practice job", exact: true }).click();
  const issued = page.waitForResponse(r => r.url().endsWith("/api/jobs") && r.request().method() === "POST");
  await page.locator('button[form="new-job"][type="submit"]').click();
  const { id } = await (await issued).json();
  await expect(guide).toHaveAttribute("data-stage", "3");
  await guide.getByRole("button", { name: "Skip", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "4");
  return { guide, id: id as string };
}

// The call step's skip is "Skip this step" when the live line is unavailable, else "Skip".
async function skipCall(guide: import("@playwright/test").Locator) {
  await guide.getByRole("button", { name: /^Skip( this step)?$/ }).click();
  await expect(guide).toHaveAttribute("data-stage", "5");
}

async function startReturn(page: Page) {
  await page.locator('[data-tour="begin-return"]:visible').click();
  await page.getByRole("button", { name: "Load practice weights", exact: true }).click();
  await page.locator('[data-tour="return-form"] button[type="submit"]').click();
}

async function ownerProposes(page: Page) {
  await page.locator('[data-tour="settlement-owner"]:visible')
    .getByRole("button", { name: "Approve and send to karigar", exact: true }).click();
  await expect(page).toHaveURL(/\/p\//);
  await page.getByLabel("Karigar’s four-digit PIN").filter({ visible: true }).fill("2468");
}

async function reject(page: Page) {
  await page.locator('[data-tour="worker-reject"]:visible').click();
  await page.getByRole("textbox", { name: "What is wrong?" }).fill("Please check the dust first.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
}

test("a judge who approves at step 5 is offered the rejection on a fresh deduction, then checks its receipt", async ({ page }) => {
  const { guide } = await toCallStep(page);
  await skipCall(guide);
  await startReturn(page);
  await ownerProposes(page);
  // Disagree leads during the tour; Approve steps back but still works.
  await expect(page.locator('[data-tour="worker-reject"]:visible')).toHaveClass(/ring-gold/);
  await page.getByRole("button", { name: "Approve", exact: true }).filter({ visible: true }).click();
  await expect(guide).toContainText("You approved it. In real life, one rejection blocks it. Let's try that.");
  await expect(page.locator('[data-tour="worker-reject"]:visible')).toBeVisible({ timeout: 20_000 }); // the fresh job's parchi
  await page.getByLabel("Karigar’s four-digit PIN").filter({ visible: true }).fill("2468");
  await reject(page);
  await expect(guide.getByRole("heading", { name: "One rejection. Settlement blocked." })).toBeVisible();
  await guide.getByRole("button", { name: "Next", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "6");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await expect(page.getByText("Matches, and the entry is intact")).toBeVisible();
  await expect(guide).not.toContainText("latest receipt");
});

test("a connection drop in step 5 is retried, and saved changes are sent before the step moves on", async ({ page }) => {
  const { guide, id } = await toCallStep(page);
  await skipCall(guide);
  let drops = 0;
  await page.route(`**/api/jobs/${id}/returns`, async route => {
    if (drops < 4) { drops++; return route.abort("internetdisconnected"); } // the send, its retry and the guided retry
    return route.continue();
  });
  await startReturn(page);
  await expect(page.getByText("Return saved on this phone").first()).toBeVisible({ timeout: 20_000 });
  await expect(guide).toContainText("Sending the changes saved on this phone…");
  await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
  // The outbox keeps trying while connected; once it lands, the step continues with the settlement.
  await expect(guide).not.toContainText("Sending the changes saved", { timeout: 20_000 });
  await expect.poll(async () => ((await (await page.request.get(`/api/jobs/${id}`)).json()) as JobDetail).state.returns.length)
    .toBe(1);
  await page.goto(`/jobs/${id}`);
  await expect(page.locator('[data-tour="settlement-owner"]:visible')).toBeVisible();
});

test("an already-settled job at step 5 offers a fresh deduction or continue; step 6 then checks the latest receipt", async ({ page }) => {
  const { guide, id } = await toCallStep(page);
  const origin = { Origin: new URL(page.url()).origin };
  // Settle it outside the tour: the owner proposes, the karigar approves.
  expect((await page.request.post(`/api/jobs/${id}/returns`, { headers: origin,
    data: { piece_g: "52.310", stones_g: "0", scrap_g: "2.940", dust_g: "0.538", final: true } })).ok()).toBe(true);
  const proposed = await (await page.request.post(`/api/jobs/${id}/settlement`, { headers: origin,
    data: { option: "adjust_pay" } })).json();
  const token = new URL(proposed.parchi_url, "http://x").pathname.split("/").pop();
  const approved = await page.request.post(`/api/p/${token}/settlement`, { headers: origin,
    data: { approve: true, proposal_seq: proposed.state.settlement.seq, pin: "2468" } });
  expect((await approved.json()).result).toBe("approved");
  await skipCall(guide);
  await expect(guide).toContainText("Both sides already approved this settlement");
  await expect(guide.getByRole("button", { name: "Start a fresh deduction" })).toBeVisible();
  await guide.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "6");
  await expect(guide).toContainText("No objection was recorded, so this checks the record's latest receipt instead.");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await expect(page.getByText("Matches, and the entry is intact")).toBeVisible();
  await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeEnabled();
});
