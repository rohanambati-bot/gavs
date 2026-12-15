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
