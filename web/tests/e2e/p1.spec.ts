import { expect, test } from "@playwright/test";
import { demoState, login, ownerRequest, resetDemo, skipWelcome } from "./helpers";

/** The features that answer the rest of brief 2.2: the agent's desk, UPI pay, the refiner, several jewellers,
 *  the lender's view, the café's assisted sign-up and offline work. */

const RAMESH = "kar_ramesh0014";

test.beforeEach(async ({ request }) => {
  await resetDemo(request);
});

test("Today shows the agent's plan and how long karigars wait for pay", async ({ page, request }) => {
  await ownerRequest(request);
  const response = await request.get("/api/agent/desk");
  expect(response.ok()).toBeTruthy();
  const desk = await response.json();
  // The UI shows only the first four plans. After 21:00 the nightly backup is
  // tomorrow's plan, so verify its scheduling without assuming it is visible.
  const nightly = desk.plan.find((p: { kind: string }) => p.kind === "nightly");
  expect(nightly).toBeDefined();
  expect(nightly.at > desk.now).toBeTruthy();
  await login(page);
  await expect(page.getByRole("heading", { name: "Agent desk" })).toBeVisible();
  const next = page.getByRole("region", { name: "Next", exact: true });
  await expect(next.getByRole("listitem")).toHaveCount(Math.min(4, desk.plan.length));
  await expect(next.getByText(/Remind you to pay Salim for #\d+/)).toBeVisible();
  await expect(page.getByText(/Paid in [\d.]+ days on average/)).toBeVisible();
});

test("the UPI record keeps bank evidence, worker confirmation and a later dispute", async ({ page, request, browser }) => {
  await ownerRequest(request);
  const [job] = await (await request.get("/api/jobs?status=settled")).json();
  expect((await request.put(`/api/karigars/${job.karigar.id}/upi`, { data: { upi_id: "salim.khan@oksbi" } })).ok()).toBeTruthy();
  await login(page);
  await page.goto(`/jobs/${job.id}`);
  const pay = page.getByRole("link", { name: /Pay ₹[\d,.]+ by UPI/ });
  await expect(pay).toHaveAttribute("href", /^upi:\/\/pay\?pa=salim\.khan%40oksbi&pn=[^&]+&am=\d+\.\d{2}&cu=INR&tn=Job%20\d+%20labour$/);
  await page.getByRole("button", { name: "I paid by UPI: record it" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/Recorded ₹[\d,]+\. A receipt went to the karigar\./)).toBeVisible();
  const ownerPayments = page.locator('[data-tour="payments"]');
  await ownerPayments.getByRole("button", { name: "Match bank statement" }).click();
  await page.getByLabel("Bank statement reference").fill("PRACTICE-UTR-2041");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(ownerPayments.getByText(/Matched to bank statement/)).toBeVisible();

  const worker = await browser.newContext();
  try {
    const receipt = await worker.newPage();
    await skipWelcome(receipt);
    await receipt.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
    const detail = await (await request.get(`/api/jobs/${job.id}`)).json();
    await receipt.goto(new URL(detail.parchi_url).pathname);
    await receipt.getByRole("button", { name: "I received it" }).click();
    await expect(receipt.getByText(/Confirmed by karigar.*Matched to bank statement/)).toBeVisible();
    await receipt.getByRole("button", { name: "Not received" }).click();
    await expect(receipt.getByText("Disputed", { exact: true })).toBeVisible();
    await page.reload();
    await expect(ownerPayments.getByText(/Confirmed by karigar.*Matched to bank statement/)).toBeVisible();
    await expect(ownerPayments.getByText("Disputed", { exact: true })).toBeVisible();
  } finally {
    await worker.close();
  }
});

test("dust goes to a refiner, who reports on a link with no login, and the owner applies it", async ({ page, browser, request }) => {
  await ownerRequest(request);
  await request.post("/api/demo/create-job", { data: {} });
  const { demo_job } = await (await request.get("/api/demo/state")).json();
  const back = await request.post(`/api/jobs/${demo_job.id}/returns`,
    { data: { piece_g: "52.310", scrap_g: "2.940", dust_g: "0.538", final: true, huid: "AB12C3" } });
  expect(back.ok()).toBeTruthy();

  await login(page);
  await page.goto(`/jobs/${demo_job.id}`);
  await expect(page.getByText(/HUID AB12C3/)).toBeVisible();
  await page.getByRole("button", { name: "Send dust to a refiner" }).click();
  await expect(page.getByText("Waiting for the refiner's report")).toBeVisible();
  const detail = await (await request.get(`/api/jobs/${demo_job.id}`)).json();
  const refinerPath = detail.refiner[0].url.replace(/^https?:\/\/[^/]+/, "");

  const refiner = await browser.newPage();
  await skipWelcome(refiner);
  await refiner.goto(refinerPath);
  await expect(refiner.getByRole("heading", { name: "Refiner's report" })).toBeVisible();
  await expect(refiner.getByText("Ramesh")).toHaveCount(0); // the refiner never sees the karigar's name
  await refiner.locator("#fine").fill("0.410");
  const slip = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=", "base64");
  await refiner.locator("#photo").setInputFiles({ name: "assay.png", mimeType: "image/png", buffer: slip });
  await refiner.getByRole("button", { name: "Send the report" }).click();
  await expect(refiner.getByText("Reported: 0.410 g fine gold")).toBeVisible();

  await page.reload();
  await expect(page.getByText("Refiner reports 0.410 g fine gold recovered from 0.538 g of dust")).toBeVisible();
  const oldLoss = detail.state.loss;
  await page.getByRole("button", { name: "Apply to the loss check" }).click();
  await expect(page.getByText("Current terms stay effective until both sides approve.").first()).toBeVisible();
  const pending = await (await request.get(`/api/jobs/${demo_job.id}`)).json();
  expect(pending.state.loss).toEqual(oldLoss);
  expect(pending.refiner[0].applied_at).toBeNull();
  const worker = await browser.newContext();
  try {
    const receipt = await worker.newPage();
    await skipWelcome(receipt);
    await receipt.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
    await receipt.goto(new URL(detail.parchi_url).pathname);
    await expect(receipt.getByRole("region", { name: "Proposed change to agreed terms" })).toBeVisible();
    await expect(receipt.getByRole("cell", { name: "0.410 g", exact: true })).toBeVisible();
    await receipt.getByRole("button", { name: "Approve replacement", exact: true }).click();
    await expect(receipt.getByText("Both sides approved this replacement.")).toBeVisible();
  } finally {
    await worker.close();
  }
  await page.reload();
  await expect(page.getByText(/^Applied\. The loss was checked again/).first()).toBeVisible();
  const applied = await (await request.get(`/api/jobs/${demo_job.id}`)).json();
  expect(applied.state.loss).not.toEqual(oldLoss);
  await refiner.reload();
  await expect(refiner.getByText("The shop has applied this report. It can no longer be changed.")).toBeVisible();
});

test("Ramesh's own page lists his work at the other jeweller, and his record has a lender's view", async ({ page, request }) => {
  const state = await demoState(request);
  const portal = state.ramesh_portal_url.replace(/^https?:\/\/[^/]+/, "");
  await skipWelcome(page);
  await page.goto(portal);
  await expect(page.getByText("दूसरे जौहरियों के साथ आपका काम")).toBeVisible();
  await expect(page.getByRole("heading", { name: "राव ज्वेलर्स" })).toBeVisible();
  await expect(page.getByText("कर्ज़ के लिए आवेदन करते समय यह रिकॉर्ड दिखाएँ।")).toBeVisible();

  const share = await (await request.post(`/api/k/${portal.split("/").pop()}/record-share`, { data: {} })).json();
  await page.evaluate(() => window.localStorage.setItem("hgh-lang", "en"));
  await page.goto(share.url.replace(/^https?:\/\/[^/]+/, ""));
  await expect(page.getByRole("heading", { name: "For a lender" })).toBeVisible();
  await expect(page.getByText("Jewellers worked with")).toBeVisible();
  await expect(page.getByRole("img", { name: "Scan to check" })).toBeVisible();
});

test("a café operator reads the consent aloud and prints a one-time helpline code", async ({ page }) => {
  await login(page);
  await page.goto(`/karigars/${RAMESH}`);
  await expect(page.getByRole("heading", { name: "Assisted sign-up (JanAI Café)" })).toBeVisible();
  await expect(page.getByText("आप जो सोना लेते और लौटाते हैं, यह दुकान उसका रिकॉर्ड रखती है", { exact: false })).toBeVisible();
  await expect(page.getByText("Helpline PIN is set")).toBeVisible(); // the demo karigars have PIN 2468
  await page.getByRole("button", { name: "Reset his PIN" }).click();
  await expect(page.getByText(/^\d{6}$/)).toBeVisible();
  await expect(page.getByText("हेल्पलाइन से जुड़ने की पर्ची")).toBeVisible();
});

test("a job issued with no network waits on the phone and is sent once when it is back", async ({ page, context, request }) => {
  await login(page);
  await page.goto("/jobs/new");
  await page.getByRole("button", { name: "Or type it" }).click();
  await page.getByRole("textbox", { name: "Or type it" }).fill("Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak");
  await page.getByRole("button", { name: "Fill the form" }).click();
  await expect(page.locator("#weight")).toHaveValue("62.4");
  await expect(page.locator("#karigar")).toHaveValue(RAMESH);
  await ownerRequest(request);
  const before = (await (await request.get("/api/jobs")).json()).length;

  await context.setOffline(true);
  await page.getByRole("button", { name: "Issue and send parchi" }).click();
  await expect(page.getByText("Saved on this phone. It will be sent when you're back online.")).toBeVisible();
  await expect(page.getByText("Offline. 1 waiting to send.")).toBeVisible();

  await context.setOffline(false);
  await expect(page.getByText("Back online: 1 sent.")).toBeVisible();
  await expect(page.getByText(/waiting to send/)).toHaveCount(0);
  expect((await (await request.get("/api/jobs")).json()).length).toBe(before + 1);
});

test("on a phone the job page shows the step and the next action, the rest under More", async ({ browser, request }) => {
  await ownerRequest(request);
  await request.post("/api/demo/create-job", { data: {} });
  const { demo_job } = await (await request.get("/api/demo/state")).json();
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
  await login(page);
  await page.goto(`/jobs/${demo_job.id}`);
  await expect(page.getByText("Step 1 of 6 · Issued")).toBeVisible();
  await expect(page.getByRole("link", { name: "Log return" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Issue more gold" })).toBeHidden();
  await page.getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("menuitem", { name: "Issue more gold" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Print / PDF" })).toBeVisible();
  await page.close();
});
