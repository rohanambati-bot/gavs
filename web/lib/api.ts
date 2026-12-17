/** A small, typed client for the FastAPI backend (proxied at /api by Next.js). */

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public field?: string,
  ) {
    super(message);
  }
}

type Options = {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  form?: FormData;
  signal?: AbortSignal;
  headers?: Record<string, string>;
  /** The server treats a repeat as a no-op (e.g. the karigar's confirm, approve or dispute). */
  retry?: boolean;
};

export async function api<T = unknown>(path: string, opts: Options = {}): Promise<T> {
  const init: RequestInit = { method: opts.method ?? (opts.body || opts.form ? "POST" : "GET"), signal: opts.signal };
  const headers: Record<string, string> = { ...(opts.headers ?? {}) };
  if (opts.form) {
    init.body = opts.form;
  } else if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
    headers["Content-Type"] = "application/json";
  }
  if (Object.keys(headers).length) init.headers = headers;
  let res: Response;
  // A dropped HTTP/2 connection fails every request on it; the next request opens a new one. Retry once
  // where repeating is harmless: reads, and writes the server deduplicates by Idempotency-Key.
  const repeatable = init.method === "GET" || opts.retry || Object.keys(headers).some(h => h.toLowerCase() === "idempotency-key");
  for (let attempt = 0; ; attempt++) {
    try {
      res = await fetch(path, { ...init, credentials: "same-origin", cache: "no-store" });
      break;
    } catch {
      if (opts.signal?.aborted || !repeatable || attempt > 0) {
        throw new ApiError(0, "offline", "Can't reach the server. Check the connection and try again.");
      }
      await new Promise(resolve => setTimeout(resolve, 400));
    }
  }
  const type = res.headers.get("content-type") ?? "";
  if (!res.ok) {
    let code = "error";
    let message = `Something went wrong (${res.status})`;
    let field: string | undefined;
    if (type.includes("application/json")) {
      const data = await res.json().catch(() => null);
      if (data?.error) {
        code = data.error.code ?? code;
        message = data.error.message ?? message;
        field = data.error.field;
      }
    }
    throw new ApiError(res.status, code, message, field);
  }
  if (type.includes("application/json")) return (await res.json()) as T;
  return (await res.blob()) as unknown as T;
}

export const fetcher = <T>(path: string) => api<T>(path);

export function isAuthError(e: unknown): boolean {
  return e instanceof ApiError && e.status === 401;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message.charAt(0).toUpperCase() + e.message.slice(1);
  return "Something went wrong. Please try again.";
}

/** The browser phone uses a scoped call token. Keep owner cookies on the web origin. */
export function keypadSocketUrl(path: string) {
  const url = new URL(path, process.env.NEXT_PUBLIC_API_ORIGIN || window.location.origin);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.href;
}

/**
 * Token-scoped live streams (parchi, karigar home) open straight to the API origin, like the owner's ticketed
 * stream. A long proxied stream shared the web origin's HTTP/2 connection; when that connection died every
 * request on it failed ("Can't reach the server").
 */
export function directStream(path: string) {
  const origin = process.env.NEXT_PUBLIC_API_ORIGIN?.replace(/\/$/, "");
  return origin ? origin + path : path;
}
