import { expect, test } from "@playwright/test";
import { skipWelcome } from "./helpers";

async function enter(page: import("@playwright/test").Page, stage = 0) {
  const started = await page.request.post("/api/demo/jury/enter", { data: { language: "en" } });
  expect(started.ok()).toBeTruthy();
  const session = await started.json();
  await skipWelcome(page);
  await page.addInitScript(({ session, stage }) => {
    localStorage.setItem("hgh-lang", "en");
    sessionStorage.setItem("hgh-jury-session", JSON.stringify(session));
    sessionStorage.setItem(`hgh-jury-guide:${session.job_id}`, JSON.stringify({ stage, exited: false }));
  }, { session, stage });
  return session;
}

test("guided story keeps actual chat and Telugu keypad in the same practice, with saved language recall", async ({ page }) => {
  const session = await enter(page);
  await page.goto("/jury?guided=1");
  const story = page.getByTestId("jury-story");
  const phone = () => story.frameLocator("iframe");
  await expect(story.getByRole("heading", { name: "1. A conversation the karigar can use" })).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await phone().getByRole("button", { name: "✅ Correct", exact: true }).click();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeEnabled();
  await story.getByRole("button", { name: "Next stage" }).click();
  async function dial() {
    await phone().locator('[data-jury="calls"]').click();
    await phone().locator('[data-jury="open-keypad"]').click();
    await phone().locator('[data-jury="dial-keypad"]').click();
  }
  await dial();
  const line = (key: string) => phone().locator(`[data-testid="keypad-lines"] [data-key="${key}"]`).first();
  const press = async (digits: string) => { for (const key of digits) await phone().locator(`button[data-dtmf="${key}"]`).click(); };
  await expect(line("lang_option")).toBeVisible();
  await press("3");
  await expect(line("confirm_identity")).toBeVisible();
  await press("1");
  await expect(line("enter_pin")).toBeVisible();
  await press("2468#");
  await expect(line("menu")).toBeVisible();
  await press("1");
  await expect(line("job_line")).toContainText("62.4");
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await story.getByRole("button", { name: "Reopen phone to check language recall" }).click();
  await expect(phone().locator('[data-jury="language"]')).toHaveValue("te");
  await dial();
  await expect(line("lang_hint")).toContainText("భాష");
  await expect(line("lang_option")).toHaveCount(0);
  await expect(line("job_line")).toHaveCount(0);
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await press("1");
  await expect(line("enter_pin")).toBeVisible();
  await press("2468#");
  await expect(line("menu")).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeEnabled();
  const thread = await (await page.request.get(`/api/sim/whatsapp/${session.phone_url.split("/").pop()}`)).json();
  expect(thread.language).toBe("te");
  expect(thread.language_chosen).toBe(true);
  expect((await (await page.request.get("/api/auth/me")).json()).shop_id).toBe(session.shop_id);
});

test("guided dispute uses real worker decision, backend payment refusal, replacement approval and shared views", async ({ page }) => {
  const session = await enter(page, 5);
  const detail = () => page.request.get(`/api/jobs/${session.job_id}`).then((r) => r.json());
  const initial = await detail();
  const token = session.parchi_url.split("/").pop();
  expect((await page.request.post(`/api/p/${token}/confirm`, { data: { version_seq: initial.state.version_seq } })).ok()).toBeTruthy();
  expect((await page.request.post(`/api/jobs/${session.job_id}/returns`, { data: { piece_g: "52.310", scrap_g: "2.940", dust_g: "0.538", final: true } })).ok()).toBeTruthy();
  expect((await page.request.post(`/api/jobs/${session.job_id}/settlement`, { data: { option: "adjust_pay" } })).ok()).toBeTruthy();
  await page.goto("/jury?guided=1");
  const story = page.getByTestId("jury-story");
  const worker = () => story.frameLocator("iframe");
  await worker().getByLabel("Karigar’s four-digit PIN").fill("2468");
  await worker().getByRole("button", { name: "Disagree", exact: true }).click();
  await worker().getByRole("textbox", { name: "What is wrong?" }).fill("Please check the dust recovery before reducing my pay");
  await worker().getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("Karigar disputed: this proposal is blocked. Original payment terms remain in force.", { exact: false })).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await story.getByRole("button", { name: "Test payment block" }).click();
  await expect(story.getByText("Backend refused payment: not_settled. The objection is still saved.")).toBeVisible();
  expect((await detail()).paid_paise).toBe(0);
  await page.reload();
  await expect(story.getByText("Backend refused payment: not_settled. The objection is still saved.")).toBeVisible();
  await story.getByRole("button", { name: "Next stage" }).click();
  await page.getByRole("button", { name: "Offer revised terms: shop absorbs", exact: true }).click();
  await story.getByRole("button", { name: "Reload live screen" }).click();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await worker().getByLabel("Karigar’s four-digit PIN").fill("2468");
  await worker().getByRole("button", { name: "Approve", exact: true }).click();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeEnabled();
  const settled = await detail();
  expect(settled.status).toBe("settled");
  expect(settled.state.settlement_history.some((p: { dispute: unknown }) => p.dispute)).toBe(true);
  await story.getByRole("button", { name: "Next stage" }).click();
  await page.getByRole("button", { name: "Verify this record", exact: true }).click();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeEnabled();
  await story.getByRole("button", { name: "Next stage" }).click();
  await story.getByRole("button", { name: "Owner view", exact: true }).click();
  const ownerRecord = story.frameLocator("iframe").locator('[data-jury="owner-record"]');
  await expect(ownerRecord).toBeVisible();
  await expect(ownerRecord.getByText("Ramesh disagreed with the settlement", { exact: true })).toHaveCount(0);
  expect((await detail()).timeline.some((event: { type: string }) => event.type === "settlement_disputed")).toBe(true);
  await story.getByRole("button", { name: "Karigar view", exact: true }).click();
  await expect(story.frameLocator("iframe").locator('[data-jury="worker-record"]')).toBeVisible();
  expect((await (await page.request.get("/api/auth/me")).json()).shop_id).toBe(session.shop_id);
});

test("guided AI draft stays unissued until human review and creates a second actual practice job", async ({ page }) => {
  const session = await enter(page, 2);
  const draftLookups: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/jobs/new") draftLookups.push(request.method());
  });
  await page.goto("/jury?guided=1");
  const story = page.getByTestId("jury-story");
  const owner = story.frameLocator("iframe");
  await expect(story.getByRole("heading", { name: "3. AI drafts; the owner reviews and issues" })).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  await owner.getByRole("button", { name: "Or type it", exact: true }).click();
  await owner.getByRole("textbox", { name: "Or type it", exact: true }).fill("Ramesh ko 10 gram 22 carat haar diya, 8% wastage, 5 tareekh tak");
  const jobsBefore = (await (await page.request.get("/api/jobs")).json()).length; // the practice shop has several karigars and jobs
  const parsed = page.waitForResponse((r) => r.url().endsWith("/api/voice/parse-job") && r.request().method() === "POST");
  await owner.getByRole("button", { name: "Fill the form", exact: true }).click();
  expect((await parsed).ok()).toBeTruthy();
  await expect(owner.locator("#weight")).toHaveValue("10");
  await expect(owner.locator('[data-jury-parsed="true"]')).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeDisabled();
  expect((await (await page.request.get("/api/jobs")).json()).length).toBe(jobsBefore); // the draft is not issued
  // Review and correct the human-controlled fields before issuing the separate demonstration draft.
  await owner.locator("#karigar").selectOption(session.karigar_id);
  await owner.locator("#labour").fill("1000");
  const today = (await (await page.request.get("/api/today")).json()).today;
  const due = new Date(`${today}T00:00:00Z`); due.setUTCDate(due.getUTCDate() + 7);
  await owner.locator("#due").fill(due.toISOString().slice(0, 10));
  await owner.getByRole("button", { name: "Issue and send parchi", exact: true }).click();
  await expect(owner.locator('[data-jury="owner-record"]')).toBeVisible();
  await expect(story.getByRole("button", { name: "Next stage" })).toBeEnabled();
  const jobs = await (await page.request.get("/api/jobs")).json();
  expect(jobs).toHaveLength(jobsBefore + 1);
  expect(jobs.find((j: { id: string }) => j.id === session.job_id).issued_mg).toBe(62400);
  expect(jobs[0].issued_mg).toBe(10000); // the newest job is the reviewed draft
  expect(draftLookups).toEqual([]);
});
