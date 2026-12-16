import { expect, test } from "@playwright/test";
import { ownerRequest, skipWelcome } from "./helpers";

test("a voice-only settlement objection plays in the owner's job history", async ({ page, browser }) => {
  await ownerRequest(page.request);
  const today = (await (await page.request.get("/api/today")).json()).today;
  const karigars = await (await page.request.get("/api/karigars")).json();
  const ramesh = karigars.find((k: { name: string }) => k.name.startsWith("Ramesh"));
  const issued = await page.request.post("/api/jobs", { data: {
    karigar_id: ramesh.id, item: "haar", karat: 22, weight_g: "62.4", wastage_pct: "8", labour_rupees: "4000",
    due_date: today, source: "form",
  } });
  expect(issued.ok()).toBeTruthy();
  const job = await issued.json();
  const path = new URL(job.parchi_url).pathname;
  const worker = await browser.newContext();
  try {
    const publicPage = await worker.newPage();
    await skipWelcome(publicPage);
    for (const [endpoint, data] of [
      [`/api${path}/confirm`, {}],
      [`/api/jobs/${job.id}/returns`, { piece_g: "60", final: true }],
      [`/api/jobs/${job.id}/settlement`, { option: "absorb" }],
    ] as const) {
      const res = await page.request.post(endpoint, { data });
      expect(res.ok()).toBeTruthy();
    }
    // Inject microphone bytes while keeping the upload, settlement and playback endpoints live.
    await publicPage.addInitScript(() => {
      localStorage.setItem("hgh-lang", "en");
      Object.defineProperty(window, "SpeechRecognition", { value: undefined });
      Object.defineProperty(window, "webkitSpeechRecognition", { value: undefined });
      Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
        value: async () => ({ getTracks: () => [{ stop() {} }] }),
      });
      class Recorder {
        mimeType = "audio/wav";
        onstop?: () => void;
        ondataavailable?: (event: { data: Blob }) => void;
        static isTypeSupported() { return true; }
        start() {}
        stop() {
          const wav = Uint8Array.from(atob("UklGRigAAABXQVZFZm10IBAAAAABAAEAwF0AAIC7AAACABAAZGF0YQQAAAAAAAAA"), (c) => c.charCodeAt(0));
          this.ondataavailable?.({ data: new Blob([wav], { type: "audio/wav" }) });
          this.onstop?.();
        }
      }
      Object.defineProperty(window, "MediaRecorder", { value: Recorder });
    });
    await publicPage.goto(`/login`);
    await publicPage.goto(path);
    await publicPage.getByLabel("Karigar’s four-digit PIN").fill("2468");
    await publicPage.getByRole("button", { name: "Disagree", exact: true }).click();
    await publicPage.getByRole("button", { name: "Say it", exact: true }).click();
    await publicPage.getByRole("button", { name: "Stop", exact: true }).click();
    await expect(publicPage.getByText("Recording attached")).toBeVisible();
    await expect(publicPage.getByRole("textbox", { name: "What is wrong?" })).toHaveValue("");
    await publicPage.getByRole("button", { name: "Send", exact: true }).click();
    await expect(publicPage.getByRole("dialog")).toHaveCount(0);

    await skipWelcome(page);
    await page.addInitScript(() => localStorage.setItem("hgh-lang", "en"));
    await page.goto(`/jobs/${job.id}`);
    const audio = page.getByLabel("Play the recorded objection");
    await expect(audio).toBeVisible();
    const src = (await audio.getAttribute("src"))!;
    const response = await page.request.get(src);
    expect(response.headers()["content-type"]).toBe("audio/wav");
    expect((await response.body()).subarray(0, 4).toString()).toBe("RIFF");
    expect((await publicPage.request.get(src)).status()).toBe(401);
    await audio.evaluate((el: HTMLAudioElement) => el.play());
    await expect.poll(() => audio.evaluate((el: HTMLAudioElement) => el.readyState)).toBeGreaterThan(0);
  } finally {
    await worker.close();
  }
});
