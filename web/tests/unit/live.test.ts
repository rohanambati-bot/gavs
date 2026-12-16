import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { keypadSocketUrl } from "@/lib/api";
import { useLive } from "@/lib/live";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.unstubAllEnvs(); vi.useRealTimers(); });

it("sends keypad tokens through the configured WSS host and defaults to local proxying", () => {
  const path = "/api/telephony/browser/helpline?token=a%2Fb&as=worker";
  vi.stubEnv("NEXT_PUBLIC_API_ORIGIN", "https://api.example.org");
  expect(keypadSocketUrl(path)).toBe("wss://api.example.org" + path);
  vi.stubEnv("NEXT_PUBLIC_API_ORIGIN", "");
  expect(keypadSocketUrl(path)).toBe(window.location.origin.replace(/^http/, "ws") + path);
});

it("lets EventSource reconnect, retries terminal proxy failures and stops on unmount", () => {
  vi.useFakeTimers();
  const sources: Source[] = [];
  class Source extends EventTarget {
    static CLOSED = 2;
    readyState = 0;
    onopen?: () => void;
    onerror?: () => void;
    close = vi.fn();
    constructor(public url: string) { super(); sources.push(this); }
  }
  vi.stubGlobal("EventSource", Source);
  const refresh = vi.fn();
  const readyState = vi.spyOn(document, "readyState", "get").mockReturnValue("interactive");
  const cancelled = renderHook(() => useLive("/api/stream/cancelled", refresh));
  cancelled.unmount();
  const { result, unmount } = renderHook(() => useLive("/api/stream", refresh));
  expect(sources).toHaveLength(0);
  readyState.mockReturnValue("complete");
  act(() => window.dispatchEvent(new Event("load")));
  expect(sources).toHaveLength(0);
  act(() => vi.runOnlyPendingTimers());
  expect(sources.map(source => source.url)).toEqual(["/api/stream"]);
  act(() => { sources[0].onerror!(); vi.advanceTimersByTime(30000); });
  expect(sources).toHaveLength(1);
  act(() => { sources[0].readyState = 2; sources[0].onerror!(); vi.advanceTimersByTime(2000); });
  expect(sources[1].url).toBe("/api/stream");
  act(() => sources[1].onopen!());
  expect(result.current).toBe(true);
  expect(refresh).toHaveBeenCalledExactlyOnceWith({ topic: "/api/stream", kind: "reconnected" });
  act(() => { sources[1].readyState = 2; sources[1].onerror!(); });
  unmount();
  vi.advanceTimersByTime(30000);
  expect(sources).toHaveLength(2);
  expect(sources[1].close).toHaveBeenCalledOnce();
});

it("reopens a stream that went silent and connects with a fresh ticket each time", async () => {
  vi.useFakeTimers();
  const sources: Source[] = [];
  class Source extends EventTarget {
    static CLOSED = 2;
    readyState = 1;
    onopen?: () => void;
    onerror?: () => void;
    close = vi.fn(() => { this.readyState = 2; });
    constructor(public url: string) { super(); sources.push(this); }
  }
  vi.stubGlobal("EventSource", Source);
  vi.spyOn(document, "readyState", "get").mockReturnValue("complete");
  let n = 0;
  const ticket = vi.fn(async () => `https://api.example/api/stream/live?t=${++n}`);
  const { unmount } = renderHook(() => useLive("/api/stream", vi.fn(), 120, ticket));
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  expect(sources.map((s) => s.url)).toEqual(["https://api.example/api/stream/live?t=1"]);
  act(() => sources[0].onopen!());
  await act(async () => { await vi.advanceTimersByTimeAsync(20000); sources[0].dispatchEvent(new Event("ping")); });
  await act(async () => { await vi.advanceTimersByTimeAsync(30000); });
  expect(sources).toHaveLength(1); // pings keep it alive
  await act(async () => { await vi.advanceTimersByTimeAsync(40000 + 2000); });
  expect(sources[0].close).toHaveBeenCalled(); // silent past 35 s: closed and reopened
  expect(sources[1].url).toBe("https://api.example/api/stream/live?t=2");
  unmount();
});
