import { NextResponse, type NextRequest } from "next/server";

const readMethods = new Set(["GET", "HEAD", "OPTIONS"]);

/** The protected preview shares the demo backend with the production frontend. */
export function proxy(request: NextRequest) {
  const backendWebOrigin = process.env.HGH_PREVIEW_BACKEND_WEB_ORIGIN;
  if (process.env.VERCEL_ENV !== "preview" || !backendWebOrigin || readMethods.has(request.method)) {
    return NextResponse.next();
  }

  // Production's origin check remains enabled. The preview verifies the browser's
  // original origin against its own Vercel-managed host before forwarding writes.
  const previewOrigins = [process.env.VERCEL_URL, process.env.VERCEL_BRANCH_URL]
    .filter(Boolean).map(host => `https://${host}`);
  const requestOrigin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (!requestOrigin || requestOrigin !== `https://${host}` || !previewOrigins.includes(requestOrigin)) {
    return NextResponse.json({ error: { code: "bad_origin", message: "request from an unknown site" } }, { status: 403 });
  }

  const headers = new Headers(request.headers);
  headers.set("origin", backendWebOrigin);
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: "/api/:path*" };
