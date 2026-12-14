import { chromium } from "../../web/node_modules/@playwright/test/index.mjs";
import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { dir: { type: "string" } } });
const dir = path.resolve(
  values.dir ??
    fileURLToPath(new URL("../../web/public/jury-media/", import.meta.url)),
);
const media = [
  ["impact", 75, 50],
  ["walkthrough", 300, 156],
];
const server = http.createServer((req, res) => {
  if (req.url === "/") {
    res
      .writeHead(200, { "Content-Type": "text/html" })
      .end("<style>body{margin:0;background:#111}video{width:100%}</style>");
    return;
  }
  if (!/^\/(impact|walkthrough)-en((?:-720p)?\.mp4|\.vtt)$/.test(req.url)) {
    res.writeHead(404).end();
    return;
  }
  const file = path.join(dir, req.url.slice(1));
  const size = fs.statSync(file, { throwIfNoEntry: false })?.size;
  if (!size) {
    res.writeHead(404).end();
    return;
  }
  const range = req.headers.range?.match(/^bytes=(\d+)-(\d*)$/);
  const start = range ? Number(range[1]) : 0;
  const end = range?.[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
  if (start > end) {
    res.writeHead(416, { "Content-Range": `bytes */${size}` }).end();
    return;
  }
  if (range) res.setHeader("Content-Range", `bytes ${start}-${end}/${size}`);
  res.writeHead(range ? 206 : 200, {
    "Accept-Ranges": "bytes",
    "Content-Length": end - start + 1,
    "Content-Type": file.endsWith(".vtt") ? "text/vtt" : "video/mp4",
  });
  const stream = fs.createReadStream(file, { start, end });
  res.on("close", () => stream.destroy());
  stream.on("error", () => res.destroy()).pipe(res);
});

async function check(page, kind, target, seek, small) {
  const suffix = small ? "-720p" : "";
  const film = kind + suffix;
  const base = kind + "-en" + suffix;
  await page.setViewportSize(
    small ? { width: 1280, height: 720 } : { width: 1920, height: 1080 },
  );
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.evaluate(
    ({ base, kind, seek }) => {
      document.body.innerHTML = `<video preload="auto" src="/${base}.mp4"><track kind="captions" src="/${kind}-en.vtt" srclang="en"></video>`;
      const video = document.querySelector("video");
      video.textTracks[0].mode = "hidden";
      video.currentTime = seek;
      video.muted = true;
      video.play().catch((error) => {
        document.body.dataset.failure = String(error);
      });
    },
    { base, kind, seek },
  );
  await page.waitForFunction(
    (seek) => {
      const video = document.querySelector("video");
      const failure = document.body.dataset.failure || video.error?.message;
      if (failure) throw new Error(failure);
      if (document.querySelector("track").readyState === 3)
        throw new Error("Caption load failed");
      return (
        !video.paused &&
        !video.seeking &&
        video.currentTime > seek + 0.5 &&
        video.webkitDecodedFrameCount > 0 &&
        video.webkitAudioDecodedByteCount > 0 &&
        video.textTracks[0].cues?.length > 0
      );
    },
    seek,
    { timeout: 20000 },
  );
  const result = await page.locator("video").evaluate((v) => ({
    duration: v.duration,
    width: v.videoWidth,
    height: v.videoHeight,
    currentTime: v.currentTime,
    paused: v.paused,
    readyState: v.readyState,
    error: v.error?.message ?? null,
    decodedVideoFrames: v.webkitDecodedFrameCount,
    decodedAudioBytes: v.webkitAudioDecodedByteCount,
    captions: v.textTracks[0].cues.length,
  }));
  if (
    Math.abs(result.duration - target) > 0.1 ||
    result.width !== (small ? 1280 : 1920) ||
    result.height !== (small ? 720 : 1080) ||
    result.error ||
    result.paused
  )
    throw new Error(`Invalid playback for ${film}: ${JSON.stringify(result)}`);
  await page
    .locator("video")
    .screenshot({ path: path.join(dir, base + "-playback.jpg") });
  console.log(film, result);
  return { film, ...result, checkedAt: new Date().toISOString() };
}

const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
  args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"],
});
try {
  await new Promise((resolve, reject) =>
    server.once("error", reject).listen(0, "127.0.0.1", resolve),
  );
  const page = await browser.newPage();
  const evidence = [];
  for (const [kind, duration, seek] of media)
    for (const small of [false, true])
      evidence.push(await check(page, kind, duration, seek, small));
  await fsp.writeFile(
    path.join(dir, "playback-evidence.json"),
    JSON.stringify(evidence, null, 2) + "\n",
  );
} finally {
  await browser.close();
  server.close();
}
