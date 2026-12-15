import { spawnSync } from "node:child_process";

const origin = "https://har-gram-hisab.vercel.app";
const readiness = await fetch(`${origin}/api/ready`, { signal: AbortSignal.timeout(90_000) });
const health = await fetch(`${origin}/api/health`, { signal: AbortSignal.timeout(15_000) });
const channels = await health.json();
if (!readiness.ok || !(await readiness.json()).ok || !health.ok || !channels.demo ||
    channels.whatsapp !== "simulator" || channels.telephony !== "browser") {
  throw new Error("Public simulator readiness check failed");
}

let passed = 0;
for (let run = 1; run <= 5; run++) {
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
console.log(`Production mobile tours: ${passed}/5 passed`);
process.exitCode = passed === 5 ? 0 : 1;
