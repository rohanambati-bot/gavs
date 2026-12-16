import { expect, test } from "@playwright/test";
import { skipWelcome } from "./helpers";

for (const [code, message] of [
  ["number_cap", "This number has already been called today."],
  ["test_number", "Live calls are in a short test, try the browser version"],
]) {
test(`outbound practice form normalizes the number, requires consent, and offers the simulator for ${code}`, async ({ page }) => {
  await skipWelcome(page);
  await page.goto("/welcome");
  let unblock!: () => void;
  const pause = new Promise<void>(resolve => { unblock = resolve; });
  await page.route("**/api/auth/me", async route => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    return route.fulfill({ response, json: { ...await response.json(), live_phone: true } });
  });
  let readinessCalled = false;
  await page.route("**/api/ready", async route => {
    await route.fulfill({ json: { ok: true } });
  });
  let submitCount = 0;
  await page.route("**/api/demo/phone-line", async route => {
    if (route.request().method() === "GET") {
      readinessCalled = true;
      await pause;
      return route.fulfill({ json: { pin: "4412", reason: null, simulator: "/phone/mock", status: "idle" } });
    }
    submitCount++;
    const sent = route.request().postDataJSON();
    expect(sent).toMatchObject({ phone: "+919876543210", consent: true });
    expect(sent).not.toHaveProperty("language"); // chosen on the call's menu, not in the form
    return route.fulfill({
      status: 409, json: { error: { code } },
    });
  });
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page).toHaveURL("/");
  const card = page.getByRole("region", { name: "Let our AI call you", exact: true });
  await expect.poll(() => readinessCalled).toBe(true);
  await expect(card.getByRole("button", { name: "Call me" })).toHaveCount(0);
  unblock();
  await expect(card.getByText("Line ready")).toBeVisible();
  await expect(card.getByText("4412")).toBeVisible();
  await card.getByLabel("Your mobile number").fill("(+91) 98765-43210");
  await expect(card.getByText("We'll call +91 98765 43210")).toBeVisible();
  await expect(card.getByLabel("Call language")).toHaveCount(0);
  const submit = card.getByRole("button", { name: "Call me" });
  await expect(submit).toBeDisabled();
  const secondary = card.getByRole("link", { name: "Can't take a call right now? Try it in the browser" });
  await expect(secondary).toHaveAttribute("href", "/phone/mock");
  await card.getByRole("checkbox").check();
  await submit.click();
  await expect(card.getByText(message)).toBeVisible();
  await expect(submit).toHaveCount(0);
  await expect(card.getByRole("link", { name: "Try it in the browser", exact: true })).toBeVisible();
  expect(submitCount).toBe(1);
});

}

test("with live calling off the practice dashboard puts the browser simulator first", async ({ page }) => {
  await skipWelcome(page);
  const requests: string[] = [];
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/telephony/vobiz/") ||
        (path === "/api/demo/phone-line" && request.method() === "POST")) requests.push(path);
  });
  await page.goto("/welcome");
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.locator('[data-tour="gold-book"]')).toBeVisible();
  const me = await page.request.get("/api/auth/me");
  expect(me.ok()).toBeTruthy();
  const session = await me.json();
  expect(session.live_phone).toBeUndefined();
  expect(session.integrations.telephony).toBe("browser");
  expect(session.integrations.whatsapp).toBe("simulator");
  const card = page.getByRole("region", { name: "Let our AI call you", exact: true });
  await expect(card.getByText("Live calls are paused; try it in the browser.")).toBeVisible();
  await expect(card.getByRole("link", { name: "Try it in the browser" })).toHaveAttribute("href", /^\/phone\//);
  await expect(card.getByLabel("Your mobile number")).toHaveCount(0);
  expect(requests).toEqual([]);
});

test("Call me opens the practice job: a call bar, the transcript drawer and changes in place, then owner approval", async ({ page }) => {
  await skipWelcome(page);
  await page.addInitScript(() => {
    class PhoneTestEvents extends EventTarget {
      constructor() {
        super();
        window.addEventListener("phone-fixture", this.update);
      }
      update = (event: Event) => this.dispatchEvent(new MessageEvent("update", {
        data: JSON.stringify((event as CustomEvent).detail),
      }));
      close() { window.removeEventListener("phone-fixture", this.update); }
    }
    Object.defineProperty(window, "EventSource", { value: PhoneTestEvents });
  });
  await page.route("**/api/auth/me", async route => {
    const response = await route.fetch();
    await route.fulfill(response.ok() ? { response, json: { ...await response.json(), live_phone: true } } : { response });
  });
  let phase = "idle";
  let approved = false;
  const callId = "call_phone_fixture";
  let job = "";
  await page.route("**/api/demo/phone-line", route => {
    if (route.request().method() === "POST") phase = "ringing";
    return route.fulfill({ json: {
      status: phase === "menu" ? "connected" : phase, simulator: "/phone/fixture", pin: "4412", reason: null,
      call_id: ["connected", "ended"].includes(phase) ? callId : null, job_id: job || null,
      phase: phase === "menu" ? "language" : phase === "ringing" ? null : "pin",
      call_language: ["connected", "ended"].includes(phase) ? "te" : null,
    } });
  });
  await page.goto("/welcome");
  const practice = page.waitForResponse(r => r.url().endsWith("/api/demo/jury/enter") && r.ok());
  await page.getByRole("button", { name: "Explore the demo shop" }).click();
  job = (await (await practice).json()).job_id;
  await page.route(`**/api/calls/${callId}`, route => route.fulfill({ json: {
    status: phase === "ended" ? "completed" : "in_progress", lang: "te", job_id: job,
    transcript: [
      { role: "agent", text: "మీ పని సిద్ధమవుతుందా?", english: "Will the job be ready?" },
      ...(phase === "ended" ? [{ role: "karigar", text: "ఇంకా రెండు రోజులు కావాలి.", english: "Requested two more days." }] : []),
    ],
    live_feed: [
      { kind: "question", text: "Will the job be ready?" },
      ...(phase === "ended" ? [
        { kind: "understood", text: "Requested two more days." },
        { kind: "action", tool: "propose_due_date", text: "Deadline proposal sent to the owner." },
      ] : []),
    ],
  } }));
  await page.route(`**/api/jobs/${job}`, async route => {
    const response = await route.fetch();
    const body = await response.json();
    body.state.due_proposals = phase === "ended" ? [{
      seq: 4, proposal_id: "proposal-fixture", call_id: callId, old_date: body.due_date, new_date: "2027-01-03",
      status: approved ? "approved" : "pending", reason: "Two more days", by: "agent", risk: null,
    }] : [];
    if (phase === "ended") body.timeline.push({ ...body.timeline.at(-1), seq: 999, payload: { call_id: callId } });
    await route.fulfill({ response, json: body });
  });
  await page.route(`**/api/jobs/${job}/due-date/decision`, route => {
    expect(route.request().postDataJSON()).toEqual({ proposal_id: "proposal-fixture", approve: true });
    approved = true;
    return route.fulfill({ json: { ok: true } });
  });
  const emit = async (kind: string) => page.evaluate(({ kind, callId, job }) => {
    window.dispatchEvent(new CustomEvent("phone-fixture", { detail: { kind, call_id: callId, job_id: job } }));
  }, { kind, callId, job });
  const card = page.getByRole("region", { name: "Let our AI call you", exact: true });
  await card.getByLabel("Your mobile number").fill("98765 43210");
  await card.getByRole("checkbox").check();
  await card.getByRole("button", { name: "Call me" }).click();
  await page.waitForURL(`**/jobs/${job}`);
  const bar = page.getByRole("region", { name: "Live call" });
  await expect(bar.getByText("Calling you now…", { exact: true })).toBeVisible();
  await expect(bar.getByText("4412")).toBeVisible();
  phase = "menu";
  await emit("phone_line");
  await expect(bar.getByText("Press 1 English · 2 Hindi · 3 Telugu · 4 Kannada")).toBeVisible();
  phase = "connected";
  await emit("phone_line");
  await expect(bar).toContainText("Will the job be ready?");
  await expect(bar.getByText("Language:")).toContainText("Telugu");
  await expect(bar.getByText(/Press 1 English/)).toHaveCount(0);
  await bar.getByRole("button", { name: /Transcript/ }).click();
  const log = bar.getByRole("log", { name: "Call transcript" });
  await expect(log).toContainText("మీ పని సిద్ధమవుతుందా?");
  phase = "ended";
  await emit("phone_line");
  await emit("call");
  await expect(bar.getByText("Call ended", { exact: true })).toBeVisible();
  await expect(log).toContainText("Caller: ఇంకా రెండు రోజులు కావాలి.");
  await expect(page.locator('[data-glow="true"]').first()).toContainText("waiting for owner");
  await expect(page.getByText(/Due date on this parchi:.*waiting for owner/)).toBeVisible();
  await expect(page.locator('li[data-glow="true"]')).toHaveCount(1); // the timeline event this call wrote
  await page.getByRole("button", { name: "Approve as owner" }).click();
  await expect.poll(() => approved).toBe(true);
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Live call panel" })).toHaveCount(0); // no transcript card at home
});
