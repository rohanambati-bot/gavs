import {
  chromium,
  expect,
} from "../../web/node_modules/@playwright/test/index.mjs";
import fs from "node:fs/promises";
const base = "http://localhost:3100";
const dir = new URL("./public/capture/", import.meta.url).pathname;
await fs.mkdir(dir, { recursive: true });
const browser = await chromium.launch({
  headless: true,
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox"],
});
const ctx = await browser.newContext({
  viewport: { width: 1600, height: 900 },
  recordVideo: { dir: dir + "raw/", size: { width: 1600, height: 900 } },
});
await ctx.addInitScript(() => {
  localStorage.setItem("hgh-welcome-seen", "1");
  localStorage.setItem("hgh-lang", "en");
});
ctx.setDefaultTimeout(15000);
const page = await ctx.newPage();
await page.goto(base + "/login");
await page.getByLabel("Passcode").fill("2026");
await page.getByRole("button", { name: "Open", exact: true }).click();
await page.waitForURL(base + "/");
await page.goto(base + "/jury");
await page.getByRole("button", { name: "Start a fresh demonstration" }).click();
await page
  .getByRole("link", { name: "Open owner's job", exact: true })
  .waitFor();
const session = await page.evaluate(() =>
  JSON.parse(sessionStorage.getItem("hgh-jury-session")),
);
await fs.writeFile(dir + "session.json", JSON.stringify(session, null, 2));
const evidence = [];
async function shot(p, name, description) {
  await p.waitForTimeout(900);
  await p.screenshot({ path: dir + name + ".png" });
  evidence.push({
    name,
    description,
    url: p
      .url()
      .replace(/\/(phone|p|k)\/[^/?]+/g, "/$1/[redacted-practice-token]"),
    capturedAt: new Date().toISOString(),
  });
  await fs.writeFile(dir + "evidence.json", JSON.stringify(evidence, null, 2));
  console.log(name);
}
await shot(
  page,
  "01-guide",
  "Fresh isolated synthetic jury shop; no external provider",
);
const phone = await ctx.newPage();
await phone.setViewportSize({ width: 520, height: 940 });
await phone.goto(base + session.phone_url.replace(/^https?:\/\/[^/]+/, ""));
await shot(
  phone,
  "02-whatsapp",
  "Actual browser WhatsApp simulator and job receipt message",
);
await phone.getByRole("tab").nth(1).click();
await phone
  .getByRole("button", { name: "Keypad helpline", exact: true })
  .click();
const picker = phone.getByLabel("Call as karigar");
await picker.waitFor();
await phone.waitForTimeout(1200);
const options = await picker
  .locator("option")
  .evaluateAll((es) =>
    es.map((e) => ({ value: e.value, text: e.textContent })),
  );
const worker =
  options.find((x) => x.value && x.text.includes("Ramesh")) ||
  options.find((x) => x.value);
await picker.selectOption(worker.value);
await phone.getByRole("button", { name: /Dial/ }).click();
const line = (key) =>
  phone.locator(`[data-testid=keypad-lines] [data-key="${key}"]`).first();
const press = async (keys) => {
  for (const k of keys) {
    await phone.locator(`button[data-dtmf="${k}"]`).click();
    await phone.waitForTimeout(250);
  }
};
await line("lang_option").waitFor();
await shot(phone, "03-language-menu", "First call offers all four languages");
await press("3");
await line("confirm_identity").waitFor();
await press("1");
await line("enter_pin").waitFor();
await press("2468#");
await line("menu").waitFor();
await shot(
  phone,
  "04-telugu-pin",
  "Telugu chosen and PIN authenticated on real helpline",
);
await phone.getByTestId("keypad-hangup").click();
await phone.getByRole("tab").nth(1).click();
await phone
  .getByRole("button", { name: /Keypad helpline|కీప్యాడ్ సహాయవాణి/ })
  .click();
await phone
  .getByLabel(/Call as karigar|కారీగర్‌గా కాల్ చేయండి/)
  .selectOption(worker.value);
await phone
  .getByRole("button", { name: /Dial|సహాయవాణికి కాల్ చేయండి/ })
  .click();
await line("lang_hint").waitFor();
await shot(
  phone,
  "05-return-telugu",
  "Later call retains Telugu without repeating first language menu",
);
await press("1");
await line("enter_pin").waitFor();
await press("2468#");
await line("menu").waitFor();
await shot(
  phone,
  "06-return-pin",
  "Returning call requires and accepts the saved PIN",
);
await press("8");
await line("lang_option").waitFor();
await shot(
  phone,
  "07-switch-language",
  "Language remains changeable with menu key 8",
);
await press("1");
await phone.waitForTimeout(800);
await phone.getByTestId("keypad-hangup").click();
const receipt = await ctx.newPage();
await receipt.goto(base + session.parchi_url.replace(/^https?:\/\/[^/]+/, ""));
await shot(receipt, "08-receipt", "Actual worker receipt before confirmation");
await receipt
  .getByRole("button", { name: "It's correct", exact: true })
  .click();
await shot(receipt, "09-confirmed", "Worker confirmed the issued job");
await page.bringToFront();
await page.getByRole("button", { name: "Ring browser phone" }).click();
await phone.getByRole("button", { name: "Answer", exact: true }).click();
await line("confirm_identity").waitFor();
await press("1");
await line("enter_pin").waitFor();
await press("2468#");
await phone
  .getByRole("button", { name: "Two more days", exact: true })
  .waitFor();
await shot(
  phone,
  "10-ai-call",
  "Authenticated browser AI conversation with scripted offline brain",
);
await phone.getByRole("button", { name: "Two more days", exact: true }).click();
await shot(
  phone,
  "11-date-readback",
  "Worker asks for two more days; assistant reads it back",
);
await phone
  .getByRole("button", { name: "Yes, that's right", exact: true })
  .click();
await page.getByText("asks to move the date", { exact: false }).waitFor();
await page
  .getByRole("button", { name: "Approve", exact: true })
  .scrollIntoViewIfNeeded();
await shot(
  page,
  "12-date-pending",
  "Date proposal pending; owner approval is required before final return",
);
await page.getByRole("button", { name: "Approve", exact: true }).click();
await page
  .getByRole("button", { name: "Enter the reference return" })
  .waitFor();
await shot(
  page,
  "13-date-approved",
  "Owner approved date before the final return",
);
await page.getByRole("button", { name: "Enter the reference return" }).click();
await page
  .getByRole("button", { name: "Propose labour adjustment" })
  .scrollIntoViewIfNeeded();
await shot(
  page,
  "14-loss",
  "Real 62.400g issue and 52.310g piece + 2.940g scrap + 0.538g dust calculation",
);
await page.getByRole("button", { name: "Propose labour adjustment" }).click();
await receipt.reload();
await receipt
  .getByRole("button", { name: "Disagree", exact: true })
  .scrollIntoViewIfNeeded();
await shot(
  receipt,
  "15-proposal",
  "Worker sees the actual labour adjustment proposal",
);
await receipt.getByRole("button", { name: "Disagree", exact: true }).click();
await receipt
  .getByRole("textbox", { name: "What is wrong?" })
  .fill("Check dust recovery before reducing my pay");
await shot(
  receipt,
  "16-objection",
  "Worker enters an objection in the real dispute dialog",
);
await receipt.getByRole("button", { name: "Send", exact: true }).click();
await page.getByText("Karigar disputed:", { exact: false }).waitFor();
await page
  .getByText("Karigar disputed:", { exact: false })
  .scrollIntoViewIfNeeded();
await shot(
  page,
  "17-blocked",
  "Disputed adjustment is blocked; original payment terms remain",
);
await page
  .getByRole("button", { name: "Offer revised terms: shop absorbs" })
  .click();
await receipt.reload();
await receipt
  .getByRole("button", { name: "Approve", exact: true })
  .scrollIntoViewIfNeeded();
await shot(
  receipt,
  "18-revised",
  "Fresh replacement proposal requires worker approval",
);
await receipt.getByRole("button", { name: "Approve", exact: true }).click();
await page.getByText("Both sides approved.", { exact: false }).waitFor();
await page
  .getByRole("button", { name: "Verify this record" })
  .scrollIntoViewIfNeeded();
await shot(
  page,
  "19-both-approved",
  "Both sides approved; disputed proposal retained in history",
);
await page.getByRole("button", { name: "Verify this record" }).click();
await page.getByText("Record integrity verified", { exact: true }).waitFor();
await shot(
  page,
  "20-verified",
  "Actual successful shop hash-chain verification",
);
const checkHref = await page
  .getByRole("link", { name: /Checkable receipts/ })
  .getAttribute("href");
await page.goto(base + checkHref);
await page
  .getByText("matches", { exact: false })
  .first()
  .waitFor({ timeout: 10000 })
  .catch(() => {});
await shot(page, "21-receipt-check", "Actual job receipt code check");
await page.goto(base + "/jobs/" + session.job_id);
await shot(
  page,
  "22-job-final",
  "Final job record with settlement and audit history",
);
await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
await shot(page, "23-history", "Preserved event timeline");
await ctx.close();
for (const [name, p] of [
  ["owner", page],
  ["phone", phone],
  ["receipt", receipt],
])
  await p.video().saveAs(dir + "raw/" + name + ".webm");
await browser.close();
