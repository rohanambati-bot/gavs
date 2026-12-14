import { fireEvent, render, screen, waitFor, cleanup, act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { JuryStory, juryMilestones, type JuryPractice } from "@/components/owner/jury-story";
import { LangProvider } from "@/lib/i18n";
import type { JobDetail, Me, Settlement } from "@/lib/types";

vi.mock("swr", () => ({ default: () => ({ data: null }) }));
const practice: JuryPractice = { shop_id: "jury-shop", job_id: "necklace", phone_url: "/phone/private", parchi_url: "/p/private", portal_url: "/k/private", pin_hint: "2468" };
const me = { shop_id: practice.shop_id, demo: true, integrations: { whatsapp: "simulator", telephony: "browser", speech: false, llm: false } } as Me;
const objection: Settlement = { seq: 12, option: "adjust_pay", adjust_paise: 100, gold_back_mg: 0, loss_seq: 11,
  approvals: { owner: 12, karigar: null }, dispute: { seq: 13, text: "Check dust recovery", at: "2026-12-15" }, at: "2026-12-15" };
const job = (overrides: Partial<JobDetail["state"]> = {}, status: JobDetail["status"] = "confirmed"): JobDetail => ({
  id: practice.job_id, status, timeline: [{ actor: "owner", receipt_code: "RECEIPT" }],
  state: { confirmed_seq: 2, closed_seq: null, due_proposals: [], settlement: null, settlement_history: [], ...overrides },
} as JobDetail);
const proof = { keypad: false, recalled: false, issued: false, blocked: false, verified: false };
const view = (record = job(), verified = false) => render(<LangProvider><JuryStory practice={practice} job={record} me={me} verified={verified} /></LangProvider>);
const setStage = (stage: number) => sessionStorage.setItem("hgh-jury-guide:necklace", JSON.stringify({ stage, exited: false }));
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
beforeEach(() => { sessionStorage.clear(); localStorage.clear(); localStorage.setItem("hgh-lang", "en"); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("jury story evidence", () => {
  it("requires observed keypad, saved language recall, and an actual issued draft separately", () => {
    expect(juryMilestones(job(), proof).slice(0, 4)).toEqual([true, false, false, false]);
    expect(juryMilestones(job(), { ...proof, keypad: true }).slice(1, 3)).toEqual([false, false]);
    expect(juryMilestones(job(), { ...proof, keypad: true, recalled: true, issued: true }).slice(1, 3)).toEqual([true, true]);
  });
  it("does not complete negotiation from a pending date or replacement from owner approval alone", () => {
    const pending = { status: "pending" } as JobDetail["state"]["due_proposals"][number];
    const milestones = juryMilestones(job({ due_proposals: [pending], settlement: objection }, "loss_checked"), { ...proof, blocked: true });
    expect(milestones[3]).toBe(false);
    expect(milestones[5]).toBe(true);
    expect(milestones[6]).toBe(false);
    expect(juryMilestones(job({ settlement_history: [objection] }, "settled"), proof)[6]).toBe(true);
  });
  it("skips exploration without marking the business action complete and restarts without resetting records", () => {
    const fetch = vi.fn(); vi.stubGlobal("fetch", fetch);
    view(job({ confirmed_seq: null }));
    expect((screen.getByRole("button", { name: "Next stage" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Skip this stage" }));
    expect(screen.getByRole("heading", { name: "2. A keypad, with a remembered language" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Next stage" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Restart guide" }));
    expect(screen.getByRole("heading", { name: "1. A conversation the karigar can use" })).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
  });
  it("requires the backend not_settled refusal and retains its matching objection evidence across reload", async () => {
    setStage(5);
    const fetch = vi.fn().mockResolvedValueOnce(response({ today: "2026-12-15" }))
      .mockResolvedValueOnce(response({ error: { code: "not_settled", message: "Not settled" } }, 409));
    vi.stubGlobal("fetch", fetch);
    const first = view(job({ settlement: objection }, "loss_checked"));
    expect((screen.getByRole("button", { name: "Next stage" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Test payment block" }));
    await screen.findByText("Backend refused payment: not_settled. The objection is still saved.");
    expect((screen.getByRole("button", { name: "Next stage" }) as HTMLButtonElement).disabled).toBe(false);
    expect(fetch.mock.calls[1][0]).toBe("/api/jobs/necklace/payments");
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ amount_rupees: "1", date: "2026-12-15", method: "cash" });
    first.unmount();
    view(job({ settlement_history: [objection] }, "settled"));
    await screen.findByText("Backend refused payment: not_settled. The objection is still saved.");
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it("does not accept another error or stale local proof as a successful block", async () => {
    setStage(5);
    sessionStorage.setItem("hgh-jury-guide:necklace:blocked", JSON.stringify({ code: "not_settled", dispute_seq: 999 }));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(response({ today: "2026-12-15" }))
      .mockResolvedValueOnce(response({ error: { code: "offline", message: "Try again" } }, 503)));
    view(job({ settlement: objection }, "loss_checked"));
    fireEvent.click(screen.getByRole("button", { name: "Test payment block" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("Try again"));
    expect((screen.getByRole("button", { name: "Next stage" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByText("Backend refused payment: not_settled. The objection is still saved.")).toBeNull();
  });
  it("offers recovery and a direct route when the real target does not arrive", async () => {
    vi.useFakeTimers();
    view();
    await act(async () => { await vi.advanceTimersByTimeAsync(9000); });
    expect(screen.getByText(/The live screen is still loading/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Open this screen directly/ }).getAttribute("href")).toBe("/phone/private");
    expect(screen.getByRole("button", { name: "Reload live screen" })).toBeTruthy();
  });
  it("speaks only after a user gesture and uses browser speech without a provider request", () => {
    const speak = vi.fn(); const cancel = vi.fn();
    vi.stubGlobal("speechSynthesis", { speak, cancel });
    vi.stubGlobal("SpeechSynthesisUtterance", class { text: string; lang = ""; constructor(text: string) { this.text = text; } });
    const fetch = vi.fn(); vi.stubGlobal("fetch", fetch);
    view();
    expect(speak).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Read this stage aloud" }));
    expect(speak).toHaveBeenCalledOnce();
    expect(speak.mock.calls[0][0].lang).toBe("en-IN");
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Stop narration" }));
    expect(cancel).toHaveBeenCalledTimes(2);
  });
});
