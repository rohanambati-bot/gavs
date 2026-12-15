import { spawnSync } from "node:child_process";

const origin = "https://har-gram-hisab.vercel.app";
const readiness = await fetch(`${origin}/api/ready`, { signal: AbortSignal.timeout(90_000) });
const health = await fetch(`${origin}/api/health`, { signal: AbortSignal.timeout(15_000) });
const channels = await health.json();
if (!readiness.ok || !(await readiness.json()).ok || !health.ok || !channels.demo ||
    channels.whatsapp !== "simulator" || channels.telephony !== "browser") {
  throw new Error("Public simulator readiness check failed");
}

const renderOrigin = "https://har-gram-hisab-api.onrender.com";
try {
  const practice = await fetch(`${renderOrigin}/api/demo/jury/enter`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language: "en" }), signal: AbortSignal.timeout(45_000),
  });
  if (!practice.ok) throw new Error("Workspace creation failed");
  const cookie = practice.headers.getSetCookie().find(value => value.startsWith("hgh_session="))?.split(";")[0];
  const { job_id } = await practice.json();
  if (!cookie || !job_id) throw new Error("Missing demo session");
  const samples = [];
  for (let i = 0; i < 5; i++) {
    const start = performance.now();
    const job = await fetch(`${renderOrigin}/api/jobs/${encodeURIComponent(job_id)}`, {
      headers: { Cookie: cookie }, signal: AbortSignal.timeout(15_000),
    });
    if (!job.ok || (await job.json()).id !== job_id) throw new Error("Job read failed");
    samples.push(Math.round(performance.now() - start));
  }
  const median = [...samples].sort((a, b) => a - b)[2];
  console.log(`Direct Render job read: ${samples.join(", ")} ms (median ${median} ms)`);
} catch {
  console.log("Direct Render job read: measurement unavailable");
}

const runs = 3;
let passed = 0;
for (let run = 1; run <= runs; run++) {
  const result = spawnSync(process.execPath, [
    "node_modules/playwright/cli.js", "test", "--config", "playwright.hosted.config.ts", "--grep", "at 390px$",
  ], { encoding: "utf8", timeout: 180_000, env: process.env });
  let report;
  try {
    report = JSON.parse(result.stdout);
  } catch {
    console.log(`Run ${run}: runner exited without a Playwright report`);
    continue;
  }
  const attempt = report.suites[0]?.specs[0]?.tests[0]?.results[0];
  const ok = result.status === 0 && attempt?.status === "passed";
  passed += Number(ok);
  // Never publish Playwright's raw diagnostic output. It can contain demo session cookies.
  const location = attempt?.error?.location?.line;
  console.log(`Run ${run}: ${ok ? "PASS" : "FAIL"} in ${Math.round((attempt?.duration ?? 0) / 100) / 10}s` +
    (location ? ` (test line ${location})` : ""));
}
console.log(`Production mobile tours: ${passed}/${runs} passed`);
process.exitCode = passed === runs ? 0 : 1;
