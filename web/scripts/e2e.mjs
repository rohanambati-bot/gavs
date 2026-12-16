import { spawnSync } from "node:child_process";
import { rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const web = fileURLToPath(new URL("../", import.meta.url));
// Keep test output out of the demo's .next directory. Do not reuse Turbopack's
// cached worker results from an earlier run with different sandbox permissions.
const buildDir = "build";
rmSync(path.join(web, buildDir, "cache", "turbopack"), { recursive: true, force: true });

const env = {
  ...process.env,
  API_URL: "http://127.0.0.1:8100",
  HGH_WEB_BUILD_DIR: buildDir,
  WHATSAPP_PROVIDER: "simulator",
  TELEPHONY_PROVIDER: "browser",
  VOBIZ_LIVE_ENABLED: "false",
  SCHEDULER_ENABLED: "false",
  DEMO_NIGHTLY_RESET: "false",
  SARVAM_API_KEY: "",
  GEMINI_API_KEY: "",
  GEMINI_API_KEY_SECONDARY: "",
  LYZR_API_KEY: "",
};

function run(cli, args) {
  const result = spawnSync(process.execPath, [path.join(web, "node_modules", cli), ...args], {
    cwd: web, env, stdio: "inherit",
  });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}

run("next/dist/bin/next", ["build"]);
// Playwright's Next server inherits the same build directory and API target.
run("@playwright/test/cli.js", ["test", ...process.argv.slice(2)]);
