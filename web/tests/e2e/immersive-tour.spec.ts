import { expect, test } from "@playwright/test";
import type { JobDetail } from "../../lib/types";
import { expectNoHorizontalScroll, mockLiveCall } from "./helpers";

const capture = Boolean(process.env.HGH_RECORD_TOUR);
test.use({ video: capture ? "on" : "off" });

// The full suite shares one loopback proxy and real per-IP limits. Give each
// local scenario a documentation-range address without changing the limiter.
function testClient(baseURL: string | undefined, address: number): Record<string, string> {
  const host = baseURL && new URL(baseURL).hostname;
  return host === "localhost" || host === "127.0.0.1" ? { "x-forwarded-for": `192.0.2.${address}` } : {};
}

test.beforeEach(async ({ context, baseURL }, info) => {
  await context.setExtraHTTPHeaders(testClient(baseURL, 1 + info.line % 250));
});

for (const { width, stall, lag } of [
  { width: 390 }, { width: 1280 }, { width: 390, stall: true }, { width: 390, lag: true },
]) {
  const condition = stall ? " after a WhatsApp timeout and retry" : lag ? " after a stalled settlement handoff" : "";
  test(`actual application tour proves the whole transaction at ${width}px${condition}`, async ({ page }) => {
    test.setTimeout(Math.max(test.info().timeout, 150_000));
    await page.setViewportSize({ width, height: 850 });
    const guide = page.getByTestId("product-tour");
    const completeStage = async (n: number) => {
      await expect(guide).toHaveAttribute("data-stage", String(n));
      await expect(guide).toHaveAttribute("data-path-ready", "true");
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    };
    const saveFrame = async (name: string) => {
      if (capture) await page.screenshot({ path: test.info().outputPath(`${name}.png`) });
    };

    await page.goto("/welcome");
    const entry = page.waitForResponse(r => r.url().endsWith("/api/demo/jury/enter") && r.ok());
    await page.getByRole("button", { name: "Start guided experience" }).click();
    const practice = await (await entry).json();
    await completeStage(1);
    await expect(page).toHaveURL("/");
    await expect(page.locator('[data-tour="gold-book"]')).toBeVisible();
    await saveFrame("01-gold-book");
    await guide.getByRole("button", { name: "Next", exact: true }).click();
    await completeStage(2);
    await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
    await page.locator('[data-tour="create-parchi"]').click();
    await page.getByRole("button", { name: "Load practice job", exact: true }).click();
    await expect(page.locator("#weight")).toHaveValue("62.400");
    const issued = page.waitForResponse(r => r.url().endsWith("/api/jobs") && r.request().method() === "POST", { timeout: 30_000 });
    await page.locator('button[form="new-job"][type="submit"]').click();
    const issueResponse = await issued;
    expect(issueResponse.status()).toBe(201);
    const { id } = await issueResponse.json();
    expect(id).not.toBe(practice.job_id);
    const job = async () => (await page.request.get(`/api/jobs/${id}`)).json();

    await completeStage(3);
    await page.reload();
    await completeStage(3);
    const confirmationKeys: string[] = [];
    if (stall) {
      let releaseStall!: () => void;
      const pending = new Promise<void>(resolve => { releaseStall = resolve; });
      await page.route("**/api/sim/whatsapp/*/send", async route => {
        confirmationKeys.push(route.request().headers()["idempotency-key"]);
        if (confirmationKeys.length === 1) {
          await pending;
          await route.abort();
        } else if (confirmationKeys.length === 2) {
          releaseStall();
          await route.fulfill({ status: 503 });
        } else {
          await route.continue();
        }
      });
    }
    await page.getByRole("button", { name: "✅ Correct", exact: true }).last().click();
    if (stall) {
      const retry = page.getByRole("alert").filter({ hasText: "The confirmation did not finish." });
      await expect(retry).toBeVisible({ timeout: 15_000 });
      expect(confirmationKeys).toHaveLength(2);
      expect((await job()).state.confirmations).toHaveLength(0);
      await retry.getByRole("button", { name: "Try again" }).click();
    }
    await completeStage(4);
    expect((await job()).state.confirmations.at(-1).channel).toBe("whatsapp");
    if (stall) {
      expect(confirmationKeys).toHaveLength(3);
      expect(confirmationKeys[0]).toBeTruthy();
      expect(new Set(confirmationKeys).size).toBe(1);
      expect((await job()).state.confirmations).toHaveLength(1);
    }

    // The real AI call, with Vobiz mocked in the browser: CI never places a call, here or against production.
    const call = await mockLiveCall(page, practice.job_id);
    await page.reload();
    await completeStage(4);
    const card = page.locator('[data-tour="phone-line"]');
    await expect(guide).toContainText("Our AI will call you now");
    await expect(card).toContainText("Live calls left today: 14");
    await expect(card.getByRole("link", { name: /in the browser/ })).toHaveCount(0); // no simulator inside the tour
    await card.getByLabel("Your mobile number").fill("98765 43210");
    await card.getByRole("checkbox").check();
    await card.getByRole("button", { name: "Call me" }).click();
    await expect(page).toHaveURL(`/jobs/${practice.job_id}`);
    await expect(page.getByTestId("tour-call-pin")).toContainText("2468");
    await expect(guide).toContainText("Answer your phone");
    call.connect();
    await expect(guide).toContainText("Talk to the AI");
    call.requestDays();
    await expect(guide).toContainText("The AI made a request; the date hasn't changed yet.");
    await expect(page.locator('[data-tour="call-approve"]')).toBeVisible();
    await saveFrame("04-live-call");
    call.hangUp();
    await expect(guide).toContainText("Approve the new date as the owner");
    await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
    await page.locator('[data-tour="call-approve"]').getByRole("button", { name: "Approve as owner" }).click();
    await completeStage(5);
    const returnKeys: string[] = [];
    if (lag) {
      let releaseLostResponse!: () => void;
      const lostResponse = new Promise<void>(resolve => { releaseLostResponse = resolve; });
      await page.route(`**/api/jobs/${id}/returns`, async route => {
        returnKeys.push(route.request().headers()["idempotency-key"]);
        const response = await route.fetch();
        if (returnKeys.length === 1) {
          expect(response.ok()).toBe(true);
          await lostResponse;
          await route.abort();
        } else {
          releaseLostResponse();
          expect(response.headers()["idempotent-replay"]).toBe("true");
          await route.fulfill({ response });
        }
      });
    }
    await page.locator('[data-tour="begin-return"]:visible').click();
    await page.getByRole("button", { name: "Load practice weights", exact: true }).click();
    await page.locator('[data-tour="return-form"] button[type="submit"]').click();
    await expect(page.locator('[data-tour="settlement-owner"]:visible')).toBeVisible();
    expect((await job()).state.loss.excess_mg).toBe(1620);
    if (lag) {
      await expect.poll(() => returnKeys.length).toBe(2);
      expect(returnKeys[0]).toBeTruthy();
      expect(returnKeys[1]).toBe(returnKeys[0]);
      expect((await job()).state.returns).toHaveLength(1);
    }

    const settlement = page.locator('[data-tour="settlement-owner"]:visible');
    const proposal = page.waitForResponse(r => r.url().endsWith(`/api/jobs/${id}/settlement`) && r.request().method() === "POST",
      { timeout: 30_000 });
    let holdWorkerView = lag;
    let routeProbes = 0;
    if (lag) {
      let heldFirstRoute = false;
      await page.route(url => /^\/p\/[\w-]+$/.test(url.pathname), async route => {
        if (new URL(route.request().url()).searchParams.get("guided") === "1") {
          if (!route.request().isNavigationRequest()) routeProbes++;
          await route.continue();
        } else if (!route.request().isNavigationRequest() && !heldFirstRoute) {
          heldFirstRoute = true;
          await new Promise(resolve => setTimeout(resolve, 8000));
          await route.abort().catch(() => {}); // the document retry may already have cancelled the request
        } else {
          await route.continue();
        }
      });
      await page.route("**/api/p/*", async route => {
        if (holdWorkerView) {
          await route.fulfill({ status: 503 });
        } else {
          await route.continue();
        }
      });
    }
    await settlement.getByRole("button", { name: "Approve and send to karigar", exact: true }).click();
    const proposalResponse = await proposal;
    expect(proposalResponse.status()).toBe(200);
    expect((await proposalResponse.json()).state.settlement.approvals.owner).toBeTruthy();
    await expect(page).toHaveURL(/\/p\//);
    if (lag) {
      const recovery = guide.getByRole("button", { name: "Taking longer than usual, continue", exact: true });
      await expect(recovery).toBeVisible({ timeout: 16_000 });
      expect(routeProbes).toBeGreaterThan(0);
      await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
      expect((await job()).state.settlement.dispute).toBeNull();
      holdWorkerView = false;
      await recovery.click();
    }
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await page.getByLabel("Karigar’s four-digit PIN").fill("2468");
    await page.getByRole("button", { name: "Disagree", exact: true }).click();
    await page.getByRole("textbox", { name: "What is wrong?" }).fill("Please check the dust before reducing my pay.");
    await page.getByRole("button", { name: "Send", exact: true }).click();
    await expect(guide.getByRole("heading", { name: "One rejection. Settlement blocked." })).toBeVisible();
    await completeStage(5);
    const objection = page.locator('[data-tour="settlement-blocked"]:visible');
    await expect(objection).toContainText("this proposal is blocked");
    await expect(objection).toContainText("Please check the dust before reducing my pay.");
    await expect(page.getByText("Ramesh disagreed with the settlement", { exact: true })).toHaveCount(0);
    const { today } = await (await page.request.get("/api/today")).json();
    const denied = await page.request.post(`/api/jobs/${id}/payments`, {
      headers: { Origin: new URL(page.url()).origin },
      data: { amount_rupees: "1", date: today, method: "cash" },
    });
    expect(denied.ok()).toBe(false);
    expect((await denied.json()).error.code).toBe("not_settled");
    await saveFrame("05-settlement-blocked");
    await guide.getByRole("button", { name: "Next", exact: true }).click();
    await completeStage(6);
    await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
    await page.getByRole("button", { name: "Check", exact: true }).click();
    await expect(page.getByText("Matches, and the entry is intact")).toBeVisible();
    await guide.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByTestId("tour-finish")).toHaveAttribute("data-full", "true");
    await saveFrame("06-complete");
    await page.getByRole("button", { name: "Restart", exact: true }).click();
    await completeStage(1);
    expect((await (await page.request.get("/api/auth/me")).json()).shop_id).not.toBe(practice.shop_id);
    expect((await page.request.get(`/api/jobs/${id}`)).ok()).toBe(false);
  });
}

test("pausing and skipping preserve honest partial progress across reload", async ({ page }) => {
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Start guided experience" }).click();
  const guide = page.getByTestId("product-tour");
  await expect(guide).toHaveAttribute("data-stage", "1");
  await guide.getByRole("button", { name: "Pause" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Resume guide" }).click();
  for (let n = 1; n <= 6; n++) {
    await expect(guide).toHaveAttribute("data-stage", String(n));
    if (n === 4) { // live calls are off here: the call step explains why and offers only to skip it
      await expect(guide).toContainText("Live calls are switched off right now.");
      await expect(guide.getByRole("button", { name: "Try again" })).toHaveCount(0);
      await guide.getByRole("button", { name: "Skip this step", exact: true }).click();
      continue;
    }
    await guide.getByRole("button", { name: "Skip", exact: true }).click();
  }
  await expect(page.getByTestId("tour-finish")).toHaveAttribute("data-full", "false");
});

test("interrupted creation can be retried and the target can recover without another workspace", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  let creations = 0;
  await page.route("**/api/demo/jury/enter", async (route) => {
    creations += 1;
    if (creations === 1) await route.abort("internetdisconnected");
    else await route.continue();
  });
  await page.goto("/welcome");
  const entry = page.getByRole("button", { name: "Start guided experience" });
  await entry.click();
  await expect(page.getByRole("alert").filter({hasText: "Can't reach the server"})).toBeVisible();
  await entry.click();
  const guide = page.getByTestId("product-tour");
  await expect(guide).toHaveAttribute("data-stage", "1");
  const book = page.locator('[data-tour="gold-book"]');
  await book.evaluate(node => node.setAttribute("data-tour", "temporarily-unavailable"));
  await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeDisabled();
  await expect(guide.getByRole("button", { name: "Find the highlighted control" })).toBeVisible();
  await page.locator('[data-tour="temporarily-unavailable"]').evaluate(node => node.setAttribute("data-tour", "gold-book"));
  await expect(guide.getByRole("button", { name: "Next", exact: true })).toBeEnabled();
  expect(creations).toBe(2);
});

test("two simultaneous dashboard starts keep the two jury shops separate", async ({ browser, baseURL }) => {
  const options = { baseURL, extraHTTPHeaders: testClient(baseURL, 253) };
  const contexts = await Promise.all([browser.newContext(options), browser.newContext(options)]);
  try {
    const sessions = await Promise.all(contexts.map(async context => {
      const page = await context.newPage();
      await page.goto("/welcome");
      const entry = page.waitForResponse(r => r.url().endsWith("/api/demo/jury/enter"), { timeout: 30_000 });
      await page.getByRole("button", { name: "Start guided experience" }).click();
      const response = await entry;
      expect(response.status()).toBe(201);
      const body = await response.json();
      await expect(page.getByTestId("product-tour")).toHaveAttribute("data-stage", "1");
      return body;
    }));
    expect(sessions[0].shop_id).not.toBe(sessions[1].shop_id);
    expect((await contexts[0].request.get(`/api/jobs/${sessions[1].job_id}`)).ok()).toBe(false);
  } finally {
    await Promise.all(contexts.map(context => context.close()));
  }
});

test("a slow readiness probe shows progress and retries without creating duplicate shops", async ({ page }) => {
  let releaseWelcome!: () => void;
  const welcomeDelay = new Promise<void>(resolve => { releaseWelcome = resolve; });
  let releaseTour!: () => void;
  const tourDelay = new Promise<void>(resolve => { releaseTour = resolve; });
  let pendingTourRefresh = false;
  let readinessRequests = 0;
  let creates = 0;
  page.on("request", request => {
    if (request.url().endsWith("/api/demo/jury/enter") && request.method() === "POST") creates++;
  });
  await page.route("**/api/ready", async (route) => {
    readinessRequests++;
    if (pendingTourRefresh) {
      await tourDelay;
      await route.continue();
    } else if (readinessRequests === 1) {
      await welcomeDelay;
      await route.fulfill({ status: 503, json: { ok: false } });
    } else {
      await route.continue();
    }
  });
  await page.goto("/welcome");
  const start = page.getByRole("button", { name: "Start guided experience" });
  await start.click();
  const waking = page.getByTestId("server-waking");
  await expect(waking).toContainText("Waking up the server, about a minute…");
  await expect(waking.getByRole("progressbar")).toBeVisible();
  await expect(page.locator("video")).toBeVisible();
  expect(creates).toBe(0);
  releaseWelcome();
  await expect(page.getByTestId("product-tour")).toHaveAttribute("data-stage", "1");
  expect(creates).toBe(1);
  expect(readinessRequests).toBeGreaterThanOrEqual(2);
  pendingTourRefresh = true;
  await page.reload();
  await expect(waking).toBeVisible();
  await expect(page.getByTestId("product-tour")).toHaveCount(0);
  releaseTour();
  await expect(page.getByTestId("product-tour")).toHaveAttribute("data-stage", "1");
  expect(creates).toBe(1);
});

test("a slow issue shows the waking state and retries the same committed parchi once", async ({ page }) => {
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Start guided experience" }).click();
  await page.getByTestId("product-tour").getByRole("button", { name: "Next", exact: true }).click();
  await page.locator('[data-tour="create-parchi"]').click();
  await page.getByRole("button", { name: "Load practice job", exact: true }).click();

  const keys: string[] = [];
  let id: string | undefined;
  let replay: string | undefined;
  let releaseFirst!: () => void;
  let releaseSecond!: () => void;
  const firstHeld = new Promise<void>(resolve => { releaseFirst = resolve; });
  const secondHeld = new Promise<void>(resolve => { releaseSecond = resolve; });
  await page.route("**/api/jobs", async route => {
    if (route.request().method() !== "POST") return route.continue();
    keys.push(route.request().headers()["idempotency-key"]);
    const attempt = keys.length;
    if (attempt > 1) await secondHeld;
    const response = await route.fetch();
    if (attempt === 1) {
      id = (await response.json()).id;
      await firstHeld;
      await route.abort().catch(() => {});
    } else {
      replay = response.headers()["idempotent-replay"];
      await route.fulfill({ response });
    }
  });

  await page.locator('button[form="new-job"][type="submit"]').click();
  try {
    await expect.poll(() => id).toBeTruthy();
    await expect(page.getByRole("status").filter({ hasText: "Waking up the server…" })).toBeVisible();
    await expect.poll(() => keys.length).toBe(2);
  } finally {
    releaseFirst();
    releaseSecond();
  }
  await expect(page.getByTestId("product-tour")).toHaveAttribute("data-stage", "3");
  const issued = await page.request.get(`/api/jobs/${id}`);
  expect(issued.ok()).toBeTruthy();
  expect((await issued.json()).id).toBe(id);
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(replay).toBe("true");
});

test("the call step explains a refused call in plain words, can try again, and can be skipped", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/welcome");
  const entry = page.waitForResponse(r => r.url().endsWith("/api/demo/jury/enter") && r.ok());
  await page.getByRole("button", { name: "Start guided experience" }).click();
  const practice = await (await entry).json();
  const guide = page.getByTestId("product-tour");
  await expect(guide).toHaveAttribute("data-stage", "1");
  await mockLiveCall(page, practice.job_id);
  await page.reload();
  let refused = true;
  await page.route("**/api/demo/phone-line", async route => {
    if (route.request().method() !== "POST" || !refused) return route.fallback();
    await route.fulfill({ status: 429, json: { error: { code: "rate_limited", message: "Too many requests" } } });
  });
  for (let n = 1; n <= 3; n++) await guide.getByRole("button", { name: "Skip", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "4");
  const card = page.locator('[data-tour="phone-line"]');
  await card.getByLabel("Your mobile number").fill("98765 43210");
  await card.getByRole("checkbox").check();
  await card.getByRole("button", { name: "Call me" }).click();
  await expect(guide).toContainText("Too many requests. Wait a moment.");
  await expectNoHorizontalScroll(page);
  refused = false;
  await guide.getByRole("button", { name: "Try again" }).click();
  await expect(guide).toContainText("Our AI will call you now");
  await guide.getByRole("button", { name: "Skip", exact: true }).click();
  await expect(guide).toHaveAttribute("data-stage", "5");
});
