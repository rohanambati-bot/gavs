import { expect, test, type Page } from "@playwright/test";
import { ownerRequest, skipWelcome } from "./helpers";

// Owner on the job page (laptop), karigar on the parchi link (phone): his dispute must show without a reload.
async function setup(page: Page, browser: import("@playwright/test").Browser) {
  await ownerRequest(page.request);
  const started = await page.request.post("/api/demo/jury/start", { data: {} });
  expect(started.ok()).toBeTruthy();
  const session = await started.json();
  await skipWelcome(page);
  await page.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
  const worker = await browser.newContext();
  const phone = await worker.newPage();
  await skipWelcome(phone);
  await phone.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
  return { jobId: session.job_id as string, parchi: new URL(session.parchi_url, "http://localhost:3100").pathname, phone, worker };
}

async function dispute(phone: Page) {
  await phone.getByRole("button", { name: "Something's wrong", exact: true }).click();
  await phone.getByRole("textbox", { name: "What is wrong?" }).fill("The weight is not what I received");
  await phone.getByRole("button", { name: "Send", exact: true }).click();
  // Optimistic: on record at once, before the server answers.
  await expect(phone.getByText("Your doubt is on record", { exact: false }).first()).toBeVisible({ timeout: 1000 });
}

test("a karigar's dispute reaches the owner's open job page within 2 s over the direct live stream", async ({ page, browser }) => {
  const { jobId, parchi, phone, worker } = await setup(page, browser);
  try {
    const ticket = page.waitForResponse((r) => r.url().includes("/api/stream/ticket") && r.ok());
    await page.goto(`/jobs/${jobId}`);
    expect((await (await ticket).json()).url).toMatch(/^http:\/\/127\.0\.0\.1:8100\/api\/stream\/live\?t=/);
    await expect(page.getByText("Live", { exact: true })).toBeVisible();
    await phone.goto(parchi);
    let reloads = 0;
    page.on("framenavigated", (frame) => { if (frame === page.mainFrame()) reloads++; });
    await dispute(phone);
    await expect(page.getByText("The weight is not what I received", { exact: false }).first()).toBeVisible({ timeout: 2000 });
    expect(reloads).toBe(0);
  } finally {
    await worker.close();
  }
});

test("with live updates blocked the owner's page still shows the dispute within 4 s by polling", async ({ page, browser }) => {
  const { jobId, parchi, phone, worker } = await setup(page, browser);
  await page.route(/\/api\/stream(\/ticket|\/live)?(\?|$)/, (route) => route.abort());
  try {
    await page.goto(`/jobs/${jobId}`);
    await expect(page.getByText("Reconnecting…", { exact: true })).toBeVisible();
    await phone.goto(parchi);
    await dispute(phone);
    await expect(page.getByText("The weight is not what I received", { exact: false }).first()).toBeVisible({ timeout: 4000 });
  } finally {
    await worker.close();
  }
});

test("the karigar's confirm and settlement approval reach the owner's open job page within 2 s", async ({ page, browser }) => {
  const { jobId, parchi, phone, worker } = await setup(page, browser);
  try {
    await page.goto(`/jobs/${jobId}`);
    await expect(page.getByText("Live", { exact: true })).toBeVisible();
    await phone.goto(parchi);
    await phone.getByRole("button", { name: "It's correct", exact: true }).click();
    await expect(page.getByText("Confirmed", { exact: true }).first()).toBeVisible({ timeout: 2000 });

    const returned = await page.request.post(`/api/jobs/${jobId}/returns`, { data: {
      piece_g: "52.310", scrap_g: "2.940", dust_g: "0.538", final: true,
    } });
    expect(returned.ok()).toBeTruthy();
    await page.reload(); // the owner's own action; what follows comes from the phone
    await page.getByRole("button", { name: "Approve and send to karigar", exact: true }).click();
    await expect(page.getByText("Live", { exact: true })).toBeVisible();
    await phone.reload();
    await phone.getByLabel("Karigar’s four-digit PIN").fill("2468");
    await phone.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(phone.getByText("Settlement agreed", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Record payment", exact: true })).toBeVisible({ timeout: 2000 });
  } finally {
    await worker.close();
  }
});
