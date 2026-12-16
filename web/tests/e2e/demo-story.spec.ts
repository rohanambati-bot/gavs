import { expect, test } from "@playwright/test";
import { login, resetDemo } from "./helpers";

/**
 * The 3-minute demo, end to end, with two people: the owner on a laptop, and a judge playing
 * Ramesh on a phone. Every step goes through the real UI and the real backend.
 */
test("issue → judge confirms → agent call → return → loss → two approvals → paid → tamper caught", async ({ browser, request }) => {
  await resetDemo(request);
  const owner = await browser.newPage();
  await login(owner);

  // 1. The owner speaks (here: types) the job in Hinglish; the form fills itself.
  await owner.goto("/jobs/new");
  await owner.getByRole("button", { name: "Or type it" }).click();
  await owner.getByRole("textbox", { name: "Or type it" }).fill("Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak");
  await owner.getByRole("button", { name: "Fill the form" }).click();
  await expect(owner.locator("#weight")).toHaveValue("62.4");
  await expect(owner.locator("#karigar")).toHaveValue("kar_ramesh0014");
  await expect(owner.getByText("57.158")).toBeVisible(); // fine gold, computed
  await owner.locator("#labour").fill("25000");
  await owner.getByRole("button", { name: "Issue and send parchi" }).click();
  await expect(owner).toHaveURL(/\/jobs\/job_/);
  await expect(owner.getByText("Not confirmed yet").first()).toBeVisible();
  const jobUrl = owner.url().split("?")[0];

  // 2. The judge scans the QR and confirms as Ramesh, on a phone, in Hindi.
  const parchiUrl = await owner.locator('a[href*="/p/"]').first().getAttribute("href");
  const judge = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await judge.goto(parchiUrl!.replace(/^https?:\/\/[^/]+/, ""));
  await expect(judge.getByText("62.400").first()).toBeVisible();
  await judge.getByRole("button", { name: "सही है" }).click();
  await expect(judge.getByText("पक्का हो गया")).toBeVisible();
  // The owner's screen turns green live: no reload.
  await expect(owner.getByText("Confirmed", { exact: true }).first()).toBeVisible();
  // A second judge sees it is already confirmed.
  await judge.reload();
  await expect(judge.getByRole("button", { name: "सही है" })).toHaveCount(0);

  // 3. Jump to one day before due: the agent rings Ramesh's phone.
  const state = await (await owner.request.get("/api/demo/state")).json();
  await judge.goto(state.ramesh_phone_url.replace(/^https?:\/\/[^/]+/, ""));
  await expect(judge.getByText("Ramesh’s phone")).toBeVisible();
  const jump = await owner.request.post("/api/demo/jump", { data: { days_before_due: 1 } });
  expect(jump.ok()).toBeTruthy();
  await judge.getByRole("button", { name: "Answer" }).click();
  // Like a real call: the language menu, his name, then his PIN on the keypad. Nothing about the job before that.
  const keypadLine = (key: string) => judge.locator(`[data-testid=keypad-lines] [data-key="${key}"]`).first();
  const press = async (digits: string) => {
    for (const d of digits) await judge.locator(`button[data-dtmf="${d}"]`).click();
  };
  await expect(keypadLine("lang_option")).toBeVisible();
  await expect(judge.locator("[data-testid=keypad-lines]").getByText(/62\.4/)).toHaveCount(0);
  await press("2"); // Hindi
  await expect(keypadLine("confirm_identity")).toBeVisible();
  await press("1"); // yes, that is me
  await expect(keypadLine("enter_pin")).toBeVisible();
  await expect(judge.getByText("2468", { exact: false })).toBeVisible(); // the demo PIN hint
  await press("2468#");
  // The PIN was right: the call screen takes over and only now the agent speaks about the job.
  await expect(judge.getByText(/62\.4 ग्राम/)).toBeVisible();
  await judge.getByRole("button", { name: "दो दिन और लगेंगे" }).click();
  await expect(judge.getByText(/नई तारीख/)).toBeVisible(); // the date is read back before it is saved
  await judge.getByRole("button", { name: "हाँ सही है" }).click();
  // The owner's job page shows the request while the call is still on.
  await expect(owner.getByText("asks to move the date")).toBeVisible();

  // 4. Return from the scale; the loss card shows the slide 6 numbers.
  await owner.goto(`${jobUrl}/return`);
  await owner.locator("#piece_g").fill("52.310");
  await owner.locator("#scrap_g").fill("2.940");
  await owner.locator("#dust_g").fill("0.538");
  await owner.getByRole("button", { name: "Check the loss" }).click();
  await expect(owner).toHaveURL(jobUrl);
  const lossCard = owner.getByRole("region", { name: "Loss check" });
  await expect(lossCard.getByText("₹19,947", { exact: true })).toBeVisible();
  await expect(lossCard.getByText("1.620", { exact: false }).first()).toBeVisible();

  // 5. Two approvals: owner in the app, karigar on his parchi link.
  await owner.getByRole("button", { name: "Approve and send to karigar" }).click();
  await expect(owner.getByText("Waiting for the karigar's approval")).toBeVisible();
  await judge.goto(parchiUrl!.replace(/^https?:\/\/[^/]+/, ""));
  await expect(judge.getByRole("button", { name: "मंज़ूर है" })).toBeDisabled();
  await judge.getByLabel("कारीगर का चार अंकों का पिन").fill("2468");
  await judge.getByRole("button", { name: "मंज़ूर है" }).click();
  await expect(judge.getByText("हिसाब पक्का हुआ").first()).toBeVisible();
  await expect(owner.getByText("Both sides approved")).toBeVisible();

  // Payment.
  await owner.getByRole("button", { name: "Record payment" }).click();
  await owner.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(owner.getByText("Paid", { exact: true }).first()).toBeVisible();

  // 6. Verify, then an insider edit is caught at its exact entry.
  await owner.goto("/ledger");
  await owner.getByRole("button", { name: "Verify the log" }).click();
  await expect(owner.getByText("Every entry checks out")).toBeVisible();
  const refused = await (await owner.request.post("/api/demo/tamper/app-edit", { data: {} })).json();
  expect(refused.refused).toContain("append-only");
  await owner.request.post("/api/demo/tamper/insider-edit", { data: { piece_g: "54.310" } });
  await owner.getByRole("button", { name: "Verify the log" }).click();
  await expect(owner.getByText("The record was changed")).toBeVisible();
  await expect(owner.getByText(/Entry \d+ \(return_logged/)).toBeVisible();

  await judge.close();
  await owner.close();
});
