"""Validate both documentary cuts in isolation before replacing the jury media."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "out" / "doc"
WEB = ROOT.parents[1] / "web"
PUBLIC = WEB / "public" / "jury-media"
MODULE = WEB / "lib" / "submission-media.ts"
DURATIONS = {"impact": 75, "walkthrough": 300}
COLOR = [
    "-pix_fmt",
    "yuv420p",
    "-color_range",
    "tv",
    "-colorspace",
    "bt709",
    "-color_trc",
    "bt709",
    "-color_primaries",
    "bt709",
]
NARRATION = {
    "provider": "Indic Tiny TTS by Sulabh Katiyar (local ONNX)",
    "voice": "Indian English female · Documentary B",
    "license": "CC BY 4.0 acoustic model, MIT Vocos decoder",
    "training": "LIMMITS 2024 SYSPIN, Indian Institute of Science, Bangalore",
    "modelCard": "https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english/blob/c2b1dd7607a2198483a7373a4d861e6663cc1c7c/LICENSE.md",
    "paidCalls": 0,
}


def write_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def probe(path):
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            path,
        ]
    )
    media = json.loads(raw)
    video = next(
        stream for stream in media["streams"] if stream["codec_type"] == "video"
    )
    audio = next(
        stream for stream in media["streams"] if stream["codec_type"] == "audio"
    )
    return video, audio, float(media["format"]["duration"])


def check_video(path, target, size):
    video, audio, duration = probe(path)
    expected = {
        "codec_name": "h264",
        "width": size[0],
        "height": size[1],
        "r_frame_rate": "30/1",
        "pix_fmt": "yuv420p",
        "color_space": "bt709",
    }
    for key, value in expected.items():
        if video.get(key) != value:
            raise ValueError(f"{path} expected {key}={value}, got {video.get(key)}")
    if audio["codec_name"] != "aac" or any(
        abs(target - t) > 0.1
        for t in (duration, float(video["duration"]), float(audio["duration"]))
    ):
        raise ValueError(
            f"{path} requires AAC and {target}s synchronized video and audio"
        )
    with path.open("rb") as stream:
        header = stream.read(2_000_000)
        if b"moov" not in header or (
            b"mdat" in header and header.index(b"moov") > header.index(b"mdat")
        ):
            raise ValueError(f"{path} has no faststart MP4 index")
    return duration


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


def encode(kind, stage):
    source = SOURCE / f"{kind}.mp4"
    path = stage / f"{kind}-en.mp4"
    video, _, _ = probe(source)
    conversion = ["-c", "copy"]
    if video.get("color_space") != "bt709" or video.get("color_range") != "tv":
        conversion = [
            "-vf",
            "scale=out_range=tv:out_color_matrix=bt709",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            *COLOR,
            "-c:a",
            "copy",
        ]
    ffmpeg(
        "-i",
        source,
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        *conversion,
        "-map_metadata",
        "-1",
        "-movflags",
        "+faststart",
        path,
    )
    duration = check_video(path, DURATIONS[kind], (1920, 1080))
    ffmpeg(
        "-ss",
        "1.6",
        "-i",
        path,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        path.with_suffix(".jpg"),
    )

    smaller = stage / f"{kind}-en-720p.mp4"
    # Cap the smaller edition relative to actual delivery size even for very static cuts.
    kbps = max(
        150, min(700, int(path.stat().st_size * 8 / duration / 1000 * 0.70 - 96))
    )
    ffmpeg(
        "-i",
        path,
        "-vf",
        "scale=1280:720",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-threads",
        "6",
        "-crf",
        "24",
        "-maxrate",
        f"{kbps}k",
        "-bufsize",
        f"{2 * kbps}k",
        *COLOR,
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        smaller,
    )
    check_video(smaller, DURATIONS[kind], (1280, 720))
    if smaller.stat().st_size >= path.stat().st_size:
        raise ValueError(f"{smaller} must be smaller than its 1080p source")
    return path, smaller, duration


def timestamp(seconds):
    hours, remaining = divmod(round(seconds * 1000), 3600000)
    minutes, remaining = divmod(remaining, 60000)
    whole, ms = divmod(remaining, 1000)
    return f"{hours:02}:{minutes:02}:{whole:02}.{ms:03}"


def write_captions(path, chapters, script, duration):
    if not chapters or len(chapters) != len(script) or chapters[-1]["end"] != duration:
        raise ValueError(f"{path} script and recorded chapters differ")
    vtt = ["WEBVTT\n"]
    srt = []
    transcript = []
    last = 0
    chapter_end = 0
    for section, chapter in zip(script, chapters, strict=True):
        if chapter["start"] != chapter_end or chapter["end"] <= chapter_end:
            raise ValueError(f"{path} invalid chapter boundary at {chapter_end}")
        chapter_end = chapter["end"]
        cues = chapter["captions"]
        if not cues or " ".join(" ".join(c["text"] for c in cues).split()) != " ".join(
            section.split()
        ):
            raise ValueError(
                f"{path} caption text differs from script in chapter {len(transcript) + 1}"
            )
        transcript.append(f"[{timestamp(chapter['start'])}]\n{section}")
        for cue in cues:
            start, end = round(cue["start"], 3), round(cue["end"], 3)
            if (
                not max(last, chapter["start"]) <= start < end <= chapter_end
                or not cue["text"].strip()
            ):
                raise ValueError(f"Invalid or overlapping cue {cue}")
            last = end
            interval = f"{timestamp(start)} --> {timestamp(end)}"
            text = " ".join(cue["text"].split())
            number = len(srt) + 1
            vtt.append(f"{number}\n{interval}\n{text}\n")
            srt.append(f"{number}\n{interval.replace('.', ',')}\n{text}\n")
    for extension, chunks in [(".vtt", vtt), (".srt", srt)]:
        path.with_suffix(extension).write_text(
            "\n".join(chunks).rstrip() + "\n", encoding="utf-8"
        )
    path.with_suffix(".txt").write_text(
        "\n\n".join(transcript) + "\n", encoding="utf-8"
    )


def prepare(stage):
    scripts = json.loads((ROOT / "scripts.json").read_text())
    verification = json.loads((WEB / "public/evidence/submission.json").read_text())[
        "recordedVerification"
    ]
    for field in ["backend", "frontendUnit", "browser", "total"]:
        if str(verification[field]) not in " ".join(scripts["walkthrough"]).split():
            raise ValueError(f"Walkthrough script missing recorded {field} result")
    entries = []
    for kind, target in DURATIONS.items():
        chapters = json.loads((SOURCE / f"{kind}.json").read_text())
        write_captions(stage / f"{kind}-en.mp4", chapters, scripts[kind], target)
        path, low, duration = encode(kind, stage)
        entry = {
            "id": kind,
            "lang": "en",
            "src": f"/jury-media/{path.name}",
            "poster": f"/jury-media/{kind}-en.jpg",
            "captions": f"/jury-media/{kind}-en.vtt",
            "transcript": "\n\n".join(scripts[kind]),
            "durationSeconds": duration,
            "title": "Impact film" if kind == "impact" else "Full product walkthrough",
            "lowBandwidthSrc": f"/jury-media/{low.name}",
            "lowBandwidthBytes": low.stat().st_size,
        }
        entries.append(entry)
        manifest = dict(
            **entry,
            transcriptFile=f"/jury-media/{kind}-en.txt",
            srt=f"/jury-media/{kind}-en.srt",
            width=1920,
            height=1080,
            fps=30,
            videoCodec="h264",
            audioCodec="aac",
            pixelFormat="yuv420p",
            colorSpace="bt709",
            faststart=True,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            bytes=path.stat().st_size,
            narration=NARRATION,
            verification=verification,
            chapters=chapters,
            captionsTiming="Absolute cue boundaries from the documentary narration timeline",
            captureEvidence="video/product/public/capture/evidence.json",
        )
        write_json(stage / f"{kind}-en.manifest.json", manifest)
        print(
            kind,
            duration,
            "s / 1080p, 720p bytes:",
            path.stat().st_size,
            low.stat().st_size,
            flush=True,
        )

    write_json(
        stage / "manifest.json",
        {"media": entries, "language": "en", "narration": NARRATION},
    )
    types = """import type {Lang} from './format';
export type SubmissionMedia={id:'impact'|'walkthrough';lang:Lang;src:string;poster:string;captions:string;transcript:string;durationSeconds:number;title:string;lowBandwidthSrc?:string;lowBandwidthBytes?:number};
/** Actual exported films validated with ffprobe and browser playback. */
export const SUBMISSION_MEDIA:SubmissionMedia[]="""
    (stage.parent / MODULE.name).write_text(
        types + json.dumps(entries, ensure_ascii=False, indent=2) + ";\n"
    )
    subprocess.run(["node", ROOT / "validate-media.mjs", "--dir", stage], check=True)


def main():
    for kind in DURATIONS:
        for extension in ["mp4", "json"]:
            path = SOURCE / f"{kind}.{extension}"
            if not path.is_file():
                raise SystemExit(f"Missing documentary source: {path}")
    # Validate in a private directory. Keep earlier public media available throughout encoding.
    with tempfile.TemporaryDirectory(dir=SOURCE, prefix="stage-") as tmp:
        stage = Path(tmp) / PUBLIC.name
        stage.mkdir()
        prepare(stage)
        backup = Path(tempfile.mkdtemp(dir=SOURCE, prefix="previous-"))
        print(f"Backup directory: {backup}", flush=True)
        shutil.copy2(MODULE, backup / MODULE.name)
        os.replace(PUBLIC, backup / PUBLIC.name)
        try:
            os.replace(stage, PUBLIC)
            os.replace(stage.parent / MODULE.name, MODULE)
        except BaseException:
            if PUBLIC.exists():
                os.replace(PUBLIC, stage)
            os.replace(backup / PUBLIC.name, PUBLIC)
            raise


if __name__ == "__main__":
    main()
