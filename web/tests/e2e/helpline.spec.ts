import { type Page, expect, test } from "@playwright/test";
import { ownerRequest, resetDemo } from "./helpers";

const RAMESH = "kar_ramesh0014";
const PIN = "7391";

async function keys(page: Page, digits: string) {
  for (const d of digits) await page.locator(`button[data-dtmf="${d}"]`).click();
}

const line = (page: Page, key: string) => page.locator(`[data-testid=keypad-lines] [data-key="${key}"]`).first();

async function dial(page: Page, url: string) {
  await page.goto(url);
  await page.getByRole("tab").nth(1).click();
  await page.getByRole("button", { name: /Keypad helpline|కీప్యాడ్ సహాయవాణి/ }).click();
  const picker = page.getByLabel(/Call as karigar|కారీగర్‌గా కాల్ చేయండి/);
  await expect(picker).toBeVisible(); // demo mode: choose which seeded karigar is calling
  await picker.selectOption(RAMESH);
  await page.getByRole("button", { name: /Dial|సహాయవాణికి కాల్ చేయండి/ }).click();
}

test("keypad helpline in the browser: set a PIN, wrong PIN, then jobs, dues, confirm, ready", async ({ browser, request }) => {
  await resetDemo(request);
  const owner = await ownerRequest(request);
  const made = await (await owner.post("/api/demo/create-job", { data: {} })).json();
  const state = await (await owner.get("/api/demo/state")).json();
  const jobNo = String(state.demo_job.job_no);
  const phoneUrl = state.ramesh_phone_url.replace(/^https?:\/\/[^/]+/, "");
  // The demo karigars start with the tour PIN; a reset clears it and gives a fresh one-time setup code.
  const code = (await (await owner.post(`/api/karigars/${RAMESH}/pin-reset`, { data: {} })).json()).code as string;
  expect(code).toMatch(/^\d{6}$/);

  const phone = await browser.newPage({ viewport: { width: 390, height: 800 } });
  const errors: string[] = [];
  phone.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });

  // First call: the demo picker is there, he types the one-time code and chooses a PIN.
  await dial(phone, phoneUrl);
  await expect(line(phone, "lang_greet")).toBeVisible(); // the language menu: four options, each in its own language
  await expect(line(phone, "lang_option")).toBeVisible();
  await keys(phone, "3"); // Telugu
  await expect(line(phone, "confirm_identity")).toBeVisible();
  await keys(phone, "1"); // yes, that is me
  await expect(line(phone, "setup_code")).toBeVisible();
  await keys(phone, `${code}#`); // the prompt asks for the number and then the hash key
  await expect(line(phone, "new_pin")).toBeVisible();
  await keys(phone, `${PIN}#`);
  await expect(line(phone, "repeat_pin")).toBeVisible();
  await keys(phone, `${PIN}#`);
  await expect(line(phone, "pin_saved")).toBeVisible();
  await expect(line(phone, "menu").last()).toBeVisible();
  await phone.getByTestId("keypad-hangup").click();

  // Second call: wrong PIN once, then the right one, then every key we need.
  await dial(phone, phoneUrl);
  await expect(line(phone, "lang_hint")).toBeVisible(); // he chose Telugu last time: no menu, just "press 9 to change"
  await expect(line(phone, "lang_option")).toHaveCount(0);
  await keys(phone, "1");
  await expect(line(phone, "enter_pin")).toBeVisible();
  await keys(phone, "2468#");
  await expect(line(phone, "wrong_pin_2")).toBeVisible(); // and how many tries are left
  await keys(phone, `${PIN}#`);
  await expect(line(phone, "menu")).toBeVisible();
  await keys(phone, "1");
  await expect(line(phone, "jobs_count").or(line(phone, "jobs_none"))).toBeVisible();
  await keys(phone, "2");
  await expect(line(phone, "dues_total").or(line(phone, "dues_none"))).toBeVisible();
  await keys(phone, `4${jobNo}#`);
  await expect(line(phone, "readback_parchi")).toBeVisible();
  await keys(phone, "1");
  await expect(line(phone, "done_parchi")).toBeVisible();
  await keys(phone, `3${jobNo}#`);
  await expect(line(phone, "readback_ready")).toBeVisible();
  await keys(phone, "1");
  await expect(line(phone, "done_ready")).toBeVisible();
  await phone.keyboard.press("0");
  await phone.keyboard.press("6");
  await expect(line(phone, "callback_saved")).toBeVisible();
  const desk = await (await owner.get("/api/agent/desk")).json();
  expect(desk.waiting).toContainEqual(expect.objectContaining({ kind: "keypad_callback", karigar_id: RAMESH }));

  // What is now in the record: the job is confirmed and marked ready through the keypad, and the chain verifies.
  const detail = JSON.stringify(await (await owner.get(`/api/jobs/${made.job_id}`)).json());
  expect(detail).toContain("keypad");
  expect(detail).toContain("karigar_marked_ready");
  const verify = await (await owner.get("/api/ledger/verify")).json();
  expect(verify.ok).toBe(true);
  expect(errors, errors.join("\n")).toEqual([]);
  await phone.close();
});

test("the helpline refuses a bad link", async ({ page }) => {
  await page.goto("/phone/not-a-real-link");
  await expect(page.getByRole("button", { name: "Keypad helpline" })).toHaveCount(0);
});
