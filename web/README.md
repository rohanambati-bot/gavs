# Har Gram Hisab — web app

Next.js 16 (App Router, Tailwind v4). The jeweller's screens live in `app/(owner)`; the karigar's
pages (no login) in `app/p`, `app/k`, `app/r`, `app/phone` and `app/check`. All `/api/*` requests
are proxied to the FastAPI backend (`API_URL`, read at build time).

```bash
npm install
npm run dev          # http://localhost:3000 (backend on :8000)
npm test             # unit + component tests (Vitest)
npm run test:e2e     # production build + Playwright against a fresh backend on :8100
npm run lint && npm run typecheck
```

See the repository [README](../README.md) and [docs/](../docs) for the full picture.
