import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { upiLink } from "@/components/owner/job-panels";
import { displayPhone, fmtLocal } from "@/lib/format";
import { flush, outbox, sendOrQueue } from "@/lib/offline";

describe("demo numbers and desk times", () => {
  it("shows the seed's undialable +999 numbers as a demo number", () => {
    expect(displayPhone("+999 00000 014", "Demo number")).toBe("Demo number");
    expect(displayPhone("+99900000014")).toBe("Demo number");
    expect(displayPhone("+91 98200 00014")).toBe("+91 98200 00014");
    expect(displayPhone(null)).toBe("—");
  });

  it("shows the time alone for today, the date too for another day", () => {
    expect(fmtLocal("2026-12-04T18:00", "2026-12-04")).toBe("18:00");
    expect(fmtLocal("2026-12-05T09:00", "2026-12-04")).toBe("5 Dec 09:00");
  });
});

describe("UPI pay link", () => {
  it("fills the karigar's UPI ID, the exact amount and the job, and never anything else", () => {
    const link = upiLink("ramesh.soni@okhdfc", "Ramesh Soni", 1_234_550, 8);
    expect(link).toBe("upi://pay?pa=ramesh.soni%40okhdfc&pn=Ramesh%20Soni&am=12345.50&cu=INR&tn=Job%208%20labour");
  });
});

describe("offline outbox", () => {
  const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 201, headers: { "content-type": "application/json" } });
  beforeEach(() => window.localStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("leaves real shop data off disk when the network fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await expect(sendOrQueue("issue", "/api/jobs", { item: "ring" }, "ring")).rejects.toThrow();
    expect(outbox()).toEqual([]);
  });

  it("keeps a write made with no network, then sends it once, with the same Idempotency-Key", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const out = await sendOrQueue("issue", "/api/jobs", { item: "haar" }, "Ramesh · 62.4 g", true);
    expect(out.queued).toBe(true);
    const [queued] = outbox();
    expect(queued.path).toBe("/api/jobs");
    expect(queued.id).toMatch(/^off-[0-9a-f]{24}$/);

    const fetch = vi.fn().mockResolvedValue(ok({ id: "job_1" }));
    vi.stubGlobal("fetch", fetch);
    expect(await flush()).toEqual({ sent: 1, failed: [] });
    expect(outbox()).toEqual([]);
    const init = fetch.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBe(queued.id);
  });

  it("retries a timed-out guided return with the original Idempotency-Key", async () => {
    const fetch = vi.fn((_path: string, _init: RequestInit) => Promise.resolve(ok({ accepted: true })));
    fetch.mockImplementationOnce((_path, { signal }) => new Promise((_resolve, reject) => {
      signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
    }));
    vi.stubGlobal("fetch", fetch);
    const out = await sendOrQueue("return", "/api/jobs/j/returns", { final: true }, "return", true, 5);
    expect(out).toEqual({ queued: false, result: { accepted: true } });
    expect(fetch).toHaveBeenCalledTimes(2);
    const keys = fetch.mock.calls.map(([, init]) => new Headers(init.headers).get("Idempotency-Key"));
    expect(keys[0]).toMatch(/^off-[0-9a-f]{24}$/);
    expect(keys[1]).toBe(keys[0]);
    expect(outbox()).toEqual([]);
  });

  it("stops on a network error and keeps the rest; drops a write the server refuses, with its reason", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await sendOrQueue("issue", "/api/jobs", { n: 1 }, "first", true);
    await sendOrQueue("return", "/api/jobs/j/returns", { n: 2 }, "second", true);
    expect(await flush()).toEqual({ sent: 0, failed: [] });
    expect(outbox()).toHaveLength(2);

    const refused = new Response(JSON.stringify({ error: { code: "job_closed", message: "the job is already closed" } }),
      { status: 409, headers: { "content-type": "application/json" } });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(ok({})).mockResolvedValueOnce(refused));
    const res = await flush();
    expect(res.sent).toBe(1);
    expect(res.failed.map((f) => [f.item.label, f.reason])).toEqual([["second", "the job is already closed"]]);
    expect(outbox()).toEqual([]);
  });
});
