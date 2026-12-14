import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WelcomeScreen, formatDuration } from "@/components/public/welcome-screen";
import { WhyScreen } from "@/components/public/why-screen";
import { LangProvider } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import { INTRO_MEDIA } from "@/lib/intro-media";

const { push, mutate } = vi.hoisted(() => ({ push: vi.fn(), mutate: vi.fn().mockResolvedValue(undefined) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("swr", () => ({ useSWRConfig: () => ({ mutate }) }));

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); vi.clearAllMocks(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("public submission introduction", () => {
  it("renders the introduction without creating a demo or asking for login", () => {
    const fetch = vi.fn(); vi.stubGlobal("fetch", fetch);
    const { container } = render(<LangProvider><WelcomeScreen /></LangProvider>);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Digitizing Gold, Preserving Trust");
    expect(screen.getByRole("button", { name: "Start guided experience" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Skip to owner login" }).getAttribute("href")).toBe("/login");
    const video = container.querySelector("video")!;
    expect(video.controls).toBe(true); expect(video.autoplay).toBe(false);
    expect(video.hasAttribute("playsinline")).toBe(true);
    expect(video.querySelector("track")?.getAttribute("kind")).toBe("captions");
    expect(fetch).not.toHaveBeenCalled();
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

  it("creates an isolated demo only after clicking and preserves its session before navigating", async () => {
    const practice = { shop_id: "jury_test", job_id: "job_test", phone_url: "/phone/demo" };
    const fetch = vi.fn().mockResolvedValue({ ok: true, headers: new Headers({ "content-type": "application/json" }), json: async () => practice });
    vi.stubGlobal("fetch", fetch);
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Start guided experience" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/jury?guided=1"));
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][0]).toBe("/api/demo/jury/enter");
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ language: "en" });
    expect(JSON.parse(sessionStorage.getItem("hgh-jury-session")!)).toEqual(practice);
    expect(localStorage.getItem("hgh-welcome-seen")).toBe("1");
    expect(mutate).toHaveBeenCalledWith("/api/auth/me");
  });

  it("reports a demo bootstrap failure and allows a retry", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(<LangProvider><WelcomeScreen /></LangProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Start guided experience" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Can't reach the server"));
    expect(screen.getByRole("button", { name: "Start guided experience" }).hasAttribute("disabled")).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });
});

describe("public evidence", () => {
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
