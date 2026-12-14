import { chromium } from "../../web/node_modules/@playwright/test/index.mjs";
import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
const dir = path.resolve("web/public/jury-media");
const server = http.createServer((req, res) => {
  const name = decodeURIComponent((req.url || "").split("?")[0]).slice(1);
  if (!/^(impact|walkthrough)-en(-720p)?\.mp4$/.test(name)) {
    res.writeHead(404).end();
    return;
  }
  const file = path.join(dir, name),
    size = fs.statSync(file).size;
  const range = req.headers.range;
  if (range) {
    const [a, b] = range.replace("bytes=", "").split("-");
    const start = Number(a),
      end = b ? Math.min(Number(b), size - 1) : size - 1;
    res.writeHead(206, {
      "Content-Range": `bytes ${start}-${end}/${size}`,
      "Accept-Ranges": "bytes",
      "Content-Length": end - start + 1,
      "Content-Type": "video/mp4",
    });
    fs.createReadStream(file, { start, end }).pipe(res);
  } else {
    res.writeHead(200, {
      "Content-Length": size,
      "Content-Type": "video/mp4",
      "Accept-Ranges": "bytes",
    });
    fs.createReadStream(file).pipe(res);
  }
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const port = server.address().port;
const browser = await chromium.launch({
  headless: true,
  executablePath: "/usr/bin/chromium",
  args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"],
});
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
const evidence = [];
const media = [
  ["impact", "impact-en.mp4", 50],
  ["walkthrough", "walkthrough-en.mp4", 156],
];
if (fs.existsSync(path.join(dir, "walkthrough-en-720p.mp4")))
  media.push(["walkthrough-720p", "walkthrough-en-720p.mp4", 156]);
for (const [film, file, seek] of media) {
  if (process.argv.length > 2 && !process.argv.slice(2).includes(film))
    continue;
  await page.setContent(
    `<style>body{margin:0;background:#111}video{width:1920px;height:1080px}</style><video id="v" controls preload="auto" src="http://127.0.0.1:${port}/${file}"></video>`,
  );
  const metadata = await page.evaluate(async () => {
    const v = document.querySelector("video");
    if (v.error) throw new Error(v.error.message);
    if (v.readyState < 1)
      await new Promise((ok, no) => {
        setTimeout(() => no(new Error("Metadata timed out")), 15000);
        v.onloadedmetadata = ok;
        v.onerror = () => no(new Error("Native video decoder failed"));
      });
    return { duration: v.duration, width: v.videoWidth, height: v.videoHeight };
  });
  await page.evaluate(async (t) => {
    const v = document.querySelector("video");
    v.currentTime = t;
    await new Promise((r) => (v.onseeked = r));
    v.volume = 0.03;
    await v.play();
  }, seek);
  await page.waitForTimeout(1200);
  const playback = await page.evaluate(() => {
    const v = document.querySelector("video");
    return {
      currentTime: v.currentTime,
      paused: v.paused,
      readyState: v.readyState,
      error: v.error?.message ?? null,
      decodedVideoFrames: v.webkitDecodedFrameCount,
      decodedAudioBytes: v.webkitAudioDecodedByteCount,
    };
  });
  if (playback.paused || playback.error || playback.currentTime <= seek)
    throw new Error("Playback did not advance: " + film);
  await page
    .locator("video")
    .screenshot({
      path: path.join(dir, file.replace(".mp4", "-playback.jpg")),
    });
  evidence.push({
    film,
    ...metadata,
    ...playback,
    checkedAt: new Date().toISOString(),
  });
  await page.evaluate(() => document.querySelector("video").pause());
}
await fsp.writeFile(
  path.join(dir, "playback-evidence.json"),
  JSON.stringify(evidence, null, 2),
);
console.log(evidence);
await browser.close();
await new Promise((r) => server.close(r));
