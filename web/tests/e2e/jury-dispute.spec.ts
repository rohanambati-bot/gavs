import { expect, test } from "@playwright/test";
import { ownerRequest, skipWelcome } from "./helpers";

test("jury: objection blocks deduction and payment; replacement needs worker approval", async ({ page, browser }) => {
  await ownerRequest(page.request);
  const started = await page.request.post("/api/demo/jury/start", { data: {} });
  expect(started.ok()).toBeTruthy();
  const session = await started.json();
  const jobId = session.job_id;
  const parchi = new URL(session.parchi_url, "http://localhost:3100").pathname;
  await skipWelcome(page);
  await page.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
  const worker = await browser.newContext();
  try {
    const phone = await worker.newPage();
    await skipWelcome(phone);
    await phone.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
    await phone.goto(parchi);
    await phone.getByRole("button", { name: "It's correct", exact: true }).click();
    const returned = await page.request.post(`/api/jobs/${jobId}/returns`, { data: {
      piece_g: "52.310", scrap_g: "2.940", dust_g: "0.538", final: true,
    } });
    expect(returned.ok()).toBeTruthy();
    expect((await returned.json()).state.loss.excess_mg).toBe(1620);
    await page.goto(`/jobs/${jobId}`);
    const propose = () => Promise.all([
      page.waitForResponse((response) => response.url().endsWith(`/api/jobs/${jobId}/settlement`) && response.request().method() === "POST"),
      page.getByRole("button", { name: "Approve and send to karigar", exact: true }).click(),
    ]);
    await propose();
    let detail = await (await page.request.get(`/api/jobs/${jobId}`)).json();
    const rejectedSequence = detail.state.settlement.seq;
    await phone.reload();
    await phone.getByLabel("Karigar’s four-digit PIN").fill("2468");
    await phone.getByRole("button", { name: "Disagree", exact: true }).click();
    const reason = "Check dust recovery before reducing my pay";
    await phone.getByRole("textbox", { name: "What is wrong?" }).fill(reason);
    await phone.getByRole("button", { name: "Send", exact: true }).click();
    await expect(phone.getByRole("dialog")).toHaveCount(0);
    await page.reload();
    await expect(page.getByText(`“${reason}”`, { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Record payment", exact: true })).toHaveCount(0);
    await page.screenshot({ path: test.info().outputPath("jury-dispute.png"), fullPage: true });
    detail = await (await page.request.get(`/api/jobs/${jobId}`)).json();
    expect(detail.status).toBe("loss_checked");
    expect(detail.owed_paise).toBeNull();
    const stale = await phone.request.post(`/api${parchi}/settlement`, { data: {
      approve: true, proposal_seq: rejectedSequence, pin: "2468",
    } });
    expect((await stale.json()).result).toBe("disputed");
    const today = (await (await page.request.get("/api/today")).json()).today;
    const payment = await page.request.post(`/api/jobs/${jobId}/payments`, { data: {
      amount_rupees: "1", date: today, method: "cash",
    } });
    expect(payment.ok()).toBeFalsy();
    expect((await payment.json()).error.code).toBe("not_settled");
    await page.getByRole("radio").filter({ hasText: /absorb/i }).click();
    await propose();
    detail = await (await page.request.get(`/api/jobs/${jobId}`)).json();
    expect(detail.state.settlement.seq).not.toBe(rejectedSequence);
    expect(detail.status).toBe("loss_checked");
    await phone.reload();
    await phone.getByLabel("Karigar’s four-digit PIN").fill("2468");
    await phone.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByText("Both sides approved", { exact: true })).toBeVisible();
    detail = await (await page.request.get(`/api/jobs/${jobId}`)).json();
    expect(detail.status).toBe("settled");
    expect(detail.owed_paise).toBe(2500000);
    expect(detail.state.settlement_history.some((x: { dispute: unknown }) => x.dispute)).toBeTruthy();
    expect((await (await page.request.get("/api/ledger/verify")).json()).ok).toBe(true);
  } finally {
    await worker.close();
  }
});
