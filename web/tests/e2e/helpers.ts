import { type APIRequestContext, type Page, expect } from "@playwright/test";

export const PASSCODE = "2026";

/** Every visitor sees the welcome overlay once; these tests are about the screens behind it. */
export async function skipWelcome(page: Page) {
  await page.addInitScript(() => window.localStorage.setItem("hgh-welcome-seen", "1"));
}

export async function login(page: Page) {
  await skipWelcome(page);
  await page.goto("/login");
  await page.getByTestId("login-mode").click();
  await page.getByLabel("Shop ID").fill("shop_sharma");
  await page.getByLabel("Passcode").fill(PASSCODE);
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page).toHaveURL(/\/$/);
}

export async function ownerRequest(request: APIRequestContext) {
  const r = await request.post("/api/auth/login", { data: { shop_id: "shop_sharma", passcode: PASSCODE } });
  expect(r.ok()).toBeTruthy();
  return request;
}

export async function demoState(request: APIRequestContext) {
  await ownerRequest(request);
  return (await request.get("/api/demo/state")).json();
}

export async function resetDemo(request: APIRequestContext) {
  await ownerRequest(request);
  const reset = await request.post("/api/demo/reset", { data: {} });
  expect(reset.ok()).toBeTruthy();
}

/** No element pushes the page wider than the screen. */
export async function expectNoHorizontalScroll(page: Page) {
  const { scroll, width, offenders } = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    return {
      scroll: document.documentElement.scrollWidth, width: vw,
      offenders: Array.from(document.querySelectorAll("body *"))
        .filter((e) => e.getBoundingClientRect().right > vw + 1)
        .slice(0, 3).map((e) => `${e.tagName}.${String((e as HTMLElement).className).slice(0, 70)}`),
    };
  });
  expect(scroll, `${page.url()} is wider than the viewport: ${offenders.join(" | ")}`).toBeLessThanOrEqual(width + 1);
}

/** Every button and link can be named by a screen reader. */
export async function expectNamedControls(page: Page) {
  const unnamed = await page.evaluate(() => {
    const els = Array.from(document.querySelectorAll("button, a[href], [role=button]")) as HTMLElement[];
    return els.filter((el) => {
      if (el.getAttribute("aria-hidden") === "true" || el.tabIndex === -1) return false;
      const label = (el.getAttribute("aria-label") || el.textContent || el.getAttribute("title") || "").trim();
      return !label;
    }).map((el) => el.outerHTML.slice(0, 120));
  });
  expect(unnamed, "controls without an accessible name").toEqual([]);
}

/**
 * The demo phone line with Vobiz mocked in the browser: the guided tour's real-call step without placing a call
 * (safe against production too: every call request is answered here and never reaches the server).
 */
export async function mockLiveCall(page: Page, jobId: string, pin = "2468") {
  const state = { dialed: false, status: "idle", proposal: null as null | "pending" | "approved", feed: [] as object[] };
  const callId = "call_mock_tour";
  await page.route("**/api/auth/me", async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), live_phone: true } });
  });
  await page.route("**/api/demo/phone-line", async route => {
    if (route.request().method() === "POST") {
      state.dialed = true;
      state.status = "ringing";
      return route.fulfill({ json: { status: "ringing" } });
    }
    return route.fulfill({ json: {
      status: state.status, reason: null, pin, simulator: "/phone/mock", brain: "lyzr", job_id: jobId,
      call_id: state.dialed ? callId : null, phase: state.status === "connected" ? "pin" : "language",
      call_language: state.status === "idle" ? null : "te", calls_left: state.dialed ? 13 : 14,
    } });
  });
  await page.route(`**/api/calls/${callId}`, route => route.fulfill({ json: {
    id: callId, status: state.status === "ended" ? "completed" : "in_progress", lang: "te", job_id: jobId,
    transcript: state.feed.length ? [{ role: "karigar", text: "ఇంకా రెండు రోజులు కావాలి", english: "Needs 2 more days." }] : [],
    live_feed: state.feed,
  } }));
  const patched = async (response: import("@playwright/test").APIResponse) => {
    const job = await response.json();
    if (state.proposal) {
      const old = job.due_date as string;
      const next = new Date(Date.parse(old) + 2 * 86_400_000).toISOString().slice(0, 10);
      job.state.due_proposals = [...job.state.due_proposals, { seq: 900, proposal_id: "dp_mock_tour", new_date: next,
        old_date: old, reason: "Karigar asked for 2 more days on the practice call.", by: "agent", call_id: callId,
        status: state.proposal, at: new Date().toISOString(), risk: null }];
    }
    return job;
  };
  await page.route(`**/api/jobs/${jobId}`, async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: await patched(response) });
  });
  await page.route(`**/api/jobs/${jobId}/due-date/decision`, async route => {
    state.proposal = "approved";
    const response = await route.fetch({ method: "GET", url: route.request().url().replace("/due-date/decision", "") });
    await route.fulfill({ status: 200, json: await patched(response) });
  });
  return {
    connect: () => { state.status = "connected"; },
    requestDays: () => { state.proposal = "pending"; state.feed = [{ kind: "action", tool: "propose_due_date" }]; },
    hangUp: () => { state.status = "ended"; },
    approved: () => state.proposal === "approved",
  };
}
