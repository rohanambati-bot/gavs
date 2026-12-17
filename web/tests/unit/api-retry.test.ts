import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";

describe("api: one retry after a dropped connection", () => {
  afterEach(() => vi.unstubAllGlobals());
  const dropOnce = () => vi.fn().mockRejectedValueOnce(new TypeError("Failed to fetch"))
    .mockResolvedValue(Response.json({ ok: true }));

  it("retries reads and idempotent writes once", async () => {
    for (const opts of [{}, { body: {}, headers: { "Idempotency-Key": "k" } }]) {
      const fetch = dropOnce();
      vi.stubGlobal("fetch", fetch);
      expect(await api("/api/x", opts)).toEqual({ ok: true });
      expect(fetch).toHaveBeenCalledTimes(2);
    }
  });

  it("never repeats a write the server cannot deduplicate", async () => {
    const fetch = dropOnce();
    vi.stubGlobal("fetch", fetch);
    await expect(api("/api/x", { body: {} })).rejects.toMatchObject({ code: "offline" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
