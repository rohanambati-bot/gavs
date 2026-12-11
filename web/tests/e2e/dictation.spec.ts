import { expect, test } from "@playwright/test";
import { skipWelcome, ownerRequest } from "./helpers";

const examples = {
  en: "Give Ramesh 62.4 grams of gold",
  hi: "रमेश को 62.4 ग्राम सोना",
  kn: "ರಮೇಶ್‌ಗೆ 62.4 ಗ್ರಾಂ ಚಿನ್ನ",
  te: "రమేష్‌కు 62.4 గ్రాముల బంగారం",
};

for (const [language, transcript] of Object.entries(examples)) {
  test(`job microphone uses ${language} and submits the dictated words once`, async ({ page }) => {
    await ownerRequest(page.request);
    await skipWelcome(page);
    await page.addInitScript(({ language, transcript }) => {
      localStorage.setItem("hgh-lang", language);
      class Recognition {
        lang = "";
        onresult?: (event: object) => void;
        onend?: () => void;
        start() {
          window.document.body.dataset.testRecognitionLanguage = this.lang;
          const result = Object.assign([{ transcript }], { isFinal: true });
          this.onresult?.({ results: [result] });
          this.onresult?.({ results: [result] });
          this.onend?.();
        }
      }
      Object.defineProperty(window, "SpeechRecognition", { value: Recognition });
    }, { language, transcript });
    const submissions: string[] = [];
    await page.route("**/api/voice/parse-job", async (route) => {
      submissions.push(route.request().postDataJSON().text);
      await route.fulfill({ json: { weight_g: "62.4", missing: [], conflicts: [], check: [] } });
    });
    await page.goto("/jobs/new");
    await expect(page.locator("html")).toHaveAttribute("lang", language);
    await page.locator("button[aria-pressed]").filter({ has: page.locator("svg.lucide-mic") }).click();
    await expect(page.locator("#weight")).toHaveValue("62.4");
    await expect(page.locator("body")).toHaveAttribute("data-test-recognition-language", language + "-IN");
    expect(submissions).toEqual([transcript]);
  });
}

test("a denied microphone leaves the job editable and submits no partial speech", async ({ page }) => {
  await ownerRequest(page.request);
  await skipWelcome(page);
  await page.addInitScript(() => {
    localStorage.setItem("hgh-lang", "en");
    class Recognition {
      onresult?: (event: object) => void;
      onerror?: (event: object) => void;
      onend?: () => void;
      start() {
        this.onresult?.({ results: [[{ transcript: "incorrect partial words" }]] });
        this.onerror?.({ error: "not-allowed" });
        this.onend?.();
      }
    }
    Object.defineProperty(window, "SpeechRecognition", { value: Recognition });
  });
  const requests: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/voice/parse-job")) requests.push(request.url());
  });
  await page.goto("/jobs/new");
  await page.locator("button[aria-pressed]").filter({ has: page.locator("svg.lucide-mic") }).click();
  await expect(page.getByText("Microphone blocked. Allow it in the browser, or type instead.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Or type it" })).toHaveValue("");
  await expect(page.getByRole("textbox", { name: "Or type it" })).toBeEditable();
  expect(requests).toEqual([]);
});

test("a recorded job sends the selected language to server transcription", async ({ page }) => {
  await ownerRequest(page.request);
  await skipWelcome(page);
  await page.addInitScript(() => {
    localStorage.setItem("hgh-lang", "en");
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => ({ getTracks: () => [{ stop() {} }] }),
    });
    class Recorder {
      mimeType = "audio/webm";
      onstop?: () => void;
      ondataavailable?: (event: { data: Blob }) => void;
      static isTypeSupported() { return true; }
      start() {}
      stop() {
        this.ondataavailable?.({ data: new Blob(["fixture audio"]) });
        this.onstop?.();
      }
    }
    Object.defineProperty(window, "MediaRecorder", { value: Recorder });
  });
  await page.route("**/api/auth/me", async (route) => {
    const data = await (await route.fetch()).json();
    data.integrations.speech = true;
    await route.fulfill({ json: data });
  });
  let language = "";
  await page.route("**/api/voice/transcribe", async (route) => {
    language = /name="language"\r\n\r\n([^\r]+)/.exec(route.request().postDataBuffer()!.toString())?.[1] ?? "";
    await route.fulfill({ json: { text: examples.en, language: "en-IN" } });
  });
  await page.route("**/api/voice/speak", (route) => route.fulfill({ status: 503 }));
  await page.goto("/jobs/new");
  const mic = page.getByRole("button", { pressed: false }).filter({ has: page.locator("svg.lucide-mic") });
  await mic.click();
  await page.getByRole("button", { pressed: true }).filter({ has: page.locator("svg.lucide-square") }).click();
  await expect(page.locator("#weight")).toHaveValue("62.4");
  expect(language).toBe("en");
});

test("new dictation clears previous values while correcting the same job preserves them", async ({ page }) => {
  await ownerRequest(page.request);
  await skipWelcome(page);
  await page.addInitScript(() => {
    localStorage.setItem("hgh-lang", "en");
    Object.defineProperty(window, "SpeechRecognition", { value: class {} });
  });
  const karigars = await (await page.request.get("/api/karigars")).json();
  const ramesh = karigars.find((k: { name: string }) => k.name.startsWith("Ramesh")).id;
  const salim = karigars.find((k: { name: string }) => k.name.startsWith("Salim")).id;
  await page.route("**/api/voice/parse-job", async (route) => {
    const text = route.request().postDataJSON().text;
    const draft = text.includes("Salim") ? { karigar_id: salim }
      : text.includes("wastage") ? { wastage_pct: "8" }
        : { karigar_id: ramesh, weight_g: "62.4", due_date: "2027-01-15" };
    await route.fulfill({ json: { ...draft, missing: [], conflicts: [], check: [] } });
  });
  await page.goto("/jobs/new");
  const textarea = page.getByRole("textbox", { name: "Or type it" });
  await page.getByRole("button", { name: "Or type it", exact: true }).click();
  const fill = page.getByRole("button", { name: "Fill the form" });
  await textarea.fill("Give Ramesh 62.4 grams");
  await fill.click();
  await expect(page.locator("#weight")).toHaveValue("62.4");
  await page.getByText("Correct this job", { exact: true }).click();
  await textarea.fill("Set wastage to 8 percent");
  await fill.click();
  await expect(page.locator("#wastage")).toHaveValue("8");
  await expect(page.locator("#weight")).toHaveValue("62.4");
  await textarea.fill("New job for Salim");
  await fill.click();
  await expect(page.locator("#karigar")).toHaveValue(salim);
  await expect(page.locator("#weight")).toHaveValue("");
  await expect(page.locator("#due")).toHaveValue("");
});
