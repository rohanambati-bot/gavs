import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WelcomeScreen, formatDuration } from "@/components/public/welcome-screen";
import { WhyScreen } from "@/components/public/why-screen";
import { LangProvider } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import { INTRO_MEDIA } from "@/lib/intro-media";

const { push, mutate } = vi.hoisted(() => ({ push: vi.fn(), mutate: vi.fn().mockResolvedValue(undefined) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, prefetch: vi.fn() }) }));
vi.mock("swr", () => ({ useSWRConfig: () => ({ mutate }) }));

beforeEach(() => { vi.stubEnv("NEXT_PUBLIC_API_ORIGIN", ""); localStorage.clear(); sessionStorage.clear(); vi.clearAllMocks(); vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: true }))); });
afterEach(async () => { cleanup(); await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.useRealTimers(); });

describe("public submission introduction", () => {
  it("renders the introduction without switching the session or asking for login", () => {
    const fetch = vi.fn<(url: string) => Promise<Response>>(async () => Response.json({ ok: true })); vi.stubGlobal("fetch", fetch);
    const { container } = render(<LangProvider><WelcomeScreen /></LangProvider>);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Digitizing Gold, Preserving Trust");
    expect(screen.getByRole("button", { name: "Start guided experience" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Explore the demo shop" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Why we're different" })).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Skip to owner login" }).getAttribute("href")).toBe("/login");
    expect(screen.getByText("A smartphone should never be a prerequisite for financial transparency.")).toBeTruthy();
    expect(screen.getByText(/basic keypad phones \(feature phones\)/)).toBeTruthy();
    const video = container.querySelector("video")!;
    expect(video.preload).toBe("none");
    expect(video.controls).toBe(true); expect(video.autoplay).toBe(false);
    expect(video.hasAttribute("playsinline")).toBe(true);
    expect(video.querySelector("track")?.getAttribute("kind")).toBe("captions");
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/api/ready"]);
  });

  it("persists language and shows the measured duration and transcript of the selected Hindi clip", () => {
    const { container } = render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "hi" } });
    expect(localStorage.getItem("hgh-lang")).toBe("hi");
    expect(container.querySelector("video source")?.getAttribute("src")).toBe("/intro/quick-hi.mp4");
    expect(screen.getByRole("button", { name: /0:42/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /1:53/ }));
    expect(container.querySelector("video source")?.getAttribute("src")).toBe("/intro/full-hi.mp4");
    expect(container.querySelector("details p")?.textContent).toBe(INTRO_MEDIA.find((m) => m.id === "full" && m.lang === "hi")!.transcript);
  });

  it("shows a useful fallback when video playback fails", () => {
    const { container } = render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.error(container.querySelector("video")!);
    expect(screen.getByRole("status").textContent).toContain("Read the transcript");
  });

  // The welcome page reserves a workspace in the background (no session); the click redeems it.
  const reply = (url: string, practice: object) =>
    url === "/api/ready" ? { ok: true } : url === "/api/demo/jury/reserve" ? { reservation: "held", language: "en" } : practice;

  it("switches the session only after clicking, redeeming the reserved workspace, before navigating", async () => {
    const practice = { shop_id: "jury_test", job_id: "job_test", phone_url: "/phone/demo" };
    const fetch = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async url => Response.json(reply(url, practice)));
    vi.stubGlobal("fetch", fetch);
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Start guided experience" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/"));
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/api/ready", "/api/demo/jury/reserve", "/api/demo/jury/enter"]);
    expect(JSON.parse(String(fetch.mock.calls[2][1]?.body))).toEqual({ language: "en", reservation: "held" });
    expect(JSON.parse(sessionStorage.getItem("hgh-jury-session")!)).toEqual(practice);
    expect(JSON.parse(sessionStorage.getItem("hgh-immersive-practice")!)).toMatchObject({ practice, mode: "active", stage: 0 });
    expect(localStorage.getItem("hgh-welcome-seen")).toBe("1");
    expect(localStorage.getItem("hgh-lang")).toBe("en");
    expect(mutate).toHaveBeenCalledWith("/api/auth/me");
  });

  it("waits for a cold backend before reserving one shop and redeeming it on the web origin", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_ORIGIN", "https://api.example.org");
    vi.useFakeTimers();
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response("", { status: 503 }))
      .mockResolvedValueOnce(new Response("", { status: 504 }))
      .mockResolvedValueOnce(Response.json({ ok: true }))
      .mockResolvedValueOnce(Response.json({ reservation: "held", language: "en" }))
      .mockResolvedValueOnce(Response.json({ shop_id: "shop", job_id: "job" }));
    vi.stubGlobal("fetch", fetch);
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Start guided experience" }));
    await act(() => vi.advanceTimersByTimeAsync(3100));
    expect(screen.getByRole("status").textContent).toContain("Waking up the server");
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(fetch.mock.calls.map(([url]) => url))
      .toEqual(["/api/ready", "/api/ready", "/api/ready", "/api/demo/jury/reserve", "/api/demo/jury/enter"]);
    expect(fetch.mock.calls[4][1]).toMatchObject({ method: "POST", credentials: "same-origin" });
    expect(push).toHaveBeenCalledExactlyOnceWith("/");
  });

  it("reports a demo bootstrap failure and allows a retry", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/ready") return Response.json({ ok: true });
      throw new Error("offline");
    }));
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Start guided experience" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Can't reach the server"));
    expect(screen.getByRole("button", { name: "Start guided experience" }).hasAttribute("disabled")).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });

  it("opens a fresh practice shop at the dashboard when the visitor chooses free exploration", async () => {
    const practice = { shop_id: "jury_explore", job_id: "job_test", phone_url: "/phone/demo" };
    const fetch = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async url => Response.json(reply(url, practice)));
    vi.stubGlobal("fetch", fetch);
    localStorage.setItem("hgh-tour-pending", "1");
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Explore the demo shop" }));

    await waitFor(() => expect(push).toHaveBeenCalledExactlyOnceWith("/"));
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/api/ready", "/api/demo/jury/reserve", "/api/demo/jury/enter"]);
    expect(JSON.parse(sessionStorage.getItem("hgh-jury-session")!)).toEqual(practice);
    expect(localStorage.getItem("hgh-tour-pending")).toBe("");
  });
});

describe("public evidence", () => {
  it("opens the story chapters in order and shows the captured settlement states without creating a shop", () => {
    const fetch = vi.fn(); vi.stubGlobal("fetch", fetch);
    render(<LangProvider><WhyScreen /></LangProvider>);
    expect(screen.getByText("A smartphone should never be a prerequisite for financial transparency.")).toBeTruthy();
    expect(screen.getByText(/basic keypad phones \(feature phones\)/)).toBeTruthy();
    const chapterPicker = screen.getByRole("combobox", { name: "Story chapters" }) as HTMLSelectElement;
    expect(Array.from(chapterPicker.options, ({ text }) => text)).toEqual([
      "1. WhatsApp simulator", "2. PIN keypad", "3. Telugu recall", "4. Blocked deduction",
      "5. Human decisions around AI", "6. Gold reconciliation", "7. Receipt verification",
    ]);

    fireEvent.change(chapterPicker, { target: { value: "3" } });
    const capture = screen.getByRole("link", { name: "Open full image" });
    expect(capture.getAttribute("href")).toBe("/evidence/story/blocked.webp");
    fireEvent.click(screen.getByRole("button", { name: "Replacement offered" }));
    expect(capture.getAttribute("href")).toBe("/evidence/story/revised.webp");
    fireEvent.click(screen.getByRole("button", { name: "Both approved" }));
    expect(capture.getAttribute("href")).toBe("/evidence/story/approved.webp");

    fireEvent.click(screen.getByRole("button", { name: "Next chapter" }));
    expect(capture.getAttribute("href")).toBe("/evidence/story/readback.webp");
    fireEvent.change(chapterPicker, { target: { value: "6" } });
    expect(screen.getByRole("link", { name: "Check a seeded demo receipt" }).getAttribute("href")).toBe("/check?code=3DEF-33F7");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("explains private-link and simulation limits next to inspectable implementation evidence", () => {
    const { container } = render(<LangProvider><WhyScreen /></LangProvider>);
    expect(screen.getByText(/bearer links/).textContent).toContain("Keep them private");
    expect(screen.getByText(/Synthetic records/).textContent).toContain("browser telephony");
    expect(screen.getByText(/prior verification results/)).toBeTruthy();
    expect(container.querySelectorAll("details").length).toBe(6);
    expect(screen.getByRole("link", { name: "Download evidence metadata" }).getAttribute("href")).toBe("/evidence/submission.json");
  });

  it("keeps public copy complete across the four supported languages", () => {
    const keys = Object.keys(SUBMISSION_COPY.en).sort();
    for (const lang of ["hi", "kn", "te"] as const) {
      expect(Object.keys(SUBMISSION_COPY[lang]).sort()).toEqual(keys);
      expect(SUBMISSION_COPY[lang].cards.length).toBe(6);
      for (const value of Object.values(SUBMISSION_COPY[lang])) expect(value.length).toBeGreaterThan(0);
    }
    expect(formatDuration(107.875)).toBe("1:48");
    expect(formatDuration(300)).toBe("5:00");
  });
});
