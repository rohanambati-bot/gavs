import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { proxy } from "@/proxy";

const host = "example-review.vercel.app";
const canonical = "https://har-gram-hisab.vercel.app";

function request(method: string, origin?: string) {
  return new NextRequest(`https://${host}/api/demo/jury/enter`, {
    method, headers: origin ? { host, origin } : { host },
  });
}

function preview() {
  vi.stubEnv("VERCEL_ENV", "preview");
  vi.stubEnv("VERCEL_URL", host);
  vi.stubEnv("VERCEL_BRANCH_URL", "");
  vi.stubEnv("HGH_PREVIEW_BACKEND_WEB_ORIGIN", canonical);
}

afterEach(() => vi.unstubAllEnvs());

describe("protected preview API forwarding", () => {
  it("forwards a same-origin write without changing its method or session", () => {
    preview();
    const input = request("POST", `https://${host}`);
    input.headers.set("cookie", "session=local-test-fixture");
    const response = proxy(input);
    expect(response.headers.get("x-middleware-request-origin")).toBe(canonical);
    expect(response.headers.get("x-middleware-request-cookie")).toBe("session=local-test-fixture");
    expect(input.method).toBe("POST");
  });

  it("rejects foreign and missing origins before forwarding a write", () => {
    preview();
    for (const origin of [canonical, "https://another-review.vercel.app", undefined]) {
      expect(proxy(request("POST", origin)).status).toBe(403);
    }
  });

  it("passes readiness through and does not rewrite the production origin", () => {
    preview();
    expect(proxy(request("GET")).headers.get("x-middleware-request-origin")).toBeNull();
    vi.stubEnv("VERCEL_ENV", "production");
    expect(proxy(request("POST", canonical)).headers.get("x-middleware-request-origin")).toBeNull();
  });
});
