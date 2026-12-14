import type { NextConfig } from "next";

// The FastAPI backend. The browser only ever talks to this Next.js origin; /api/* is proxied,
// so the owner's session cookie stays first-party and live updates (SSE) need no CORS.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" }, // parchi and record links never leak via Referer
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(self), microphone=(self), geolocation=()" },
];

const nextConfig: NextConfig = {
  distDir: process.env.HGH_WEB_BUILD_DIR ?? ".next",
  cacheComponents: true,
  partialPrefetching: true,
  // Voice dictation replays up to 30 seconds of audio and waits for the final transcript.
  experimental: { proxyTimeout: 100_000 },
  poweredByHeader: false,
  devIndicators: false,
  // Phones on the same Wi-Fi (the judge scanning the QR, the team phone) reach the dev server by IP.
  allowedDevOrigins: ["127.0.0.1", "192.168.*.*", "10.*.*.*", "172.*.*.*", "*.ngrok-free.app", "*.trycloudflare.com"],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      // The jury walkthrough embeds these real screens on the same origin.
      ...["/phone/:token", "/p/:token", "/jobs/:id", "/check"].map((source) => ({
        source,
        headers: [
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'self'" },
        ],
      })),
      {
        // The service worker must never be cached, or a fix to it would not reach phones (Next.js PWA guide).
        source: "/sw.js",
        headers: [
          { key: "Content-Type", value: "application/javascript; charset=utf-8" },
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self'" },
        ],
      },
    ];
  },
};

export default nextConfig;
