"""Synthesize local Indian English voice auditions and score the pilot."""

import argparse
import json
import subprocess
import wave
from pathlib import Path

import numpy as np
from indic_voice import IndicVoice

PROJECT = Path(__file__).resolve().parent.parent
ASSETS = PROJECT / "public" / "audio" / "pilot"
OUTPUT = PROJECT / "out" / "pilot"
TIMELINE = json.loads((PROJECT / "pilot" / "timeline.json").read_text())
RATE = 48_000
FPS = TIMELINE["fps"]
DURATION = TIMELINE["frames"] / FPS
BEATS = TIMELINE["beats"]
APPROVAL = TIMELINE["approvalFrame"] / FPS

# The auditions share the script, with casting and delivery varied by take.
TAKES = {
    "cinematic": ("male", [0.95, 0.95, 0.90, 1.07, 0.96], [0, 0, 1.6, 0, 0.5], [beat["voiceAt"] for beat in BEATS]),
    "documentary": ("female", [1.02, 1.04, 0.94, 1.04, 1.01], [0, 0, 0.1, 0, 0], [0.30, 3.12, 5.72, 9.43, 12.50]),
    "conversational": ("male", [1.18, 0.90, 1.04, 1.09, 0.99], [0, 1.15, 0, 0.8, 0], [0.28, 3.04, 5.60, 9.32, 12.49]),
}

SPOKEN_LINES = {
    "A jeweller proposes a deduction.": "A jeweler proposes a deduction.",
    "The karigar says no.": "The carigar says no.",
    "Har Gram Hisab.": "Har Graam Hisaab.",
}


def encoder(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args],
        input=data,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1 if samples.ndim == 1 else samples.shape[1], 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


def spoken_line(
    voice: IndicVoice, line: str, speaker: str, speed: float, gain: float, seed: int
) -> np.ndarray:
    text = SPOKEN_LINES.get(line, line)
    raw = voice.synthesize(text, speaker, speed, seed).astype("<f4")
    filtered = encoder(
        "-f", "f32le", "-ar", str(voice.sample_rate), "-ac", "1", "-i", "pipe:0",
        "-af", "highpass=f=75,lowpass=f=10500,acompressor=threshold=0.12:ratio=2.2:attack=8:release=90",
        "-ar", str(RATE), "-f", "f32le", "pipe:1", data=raw.tobytes(),
    )
    samples = np.frombuffer(filtered, dtype="<f4")
    audible = np.flatnonzero(np.abs(samples) >= 0.012)
    if not audible.size:
        raise ValueError(f"Empty voice line {line!r}")
    first = max(0, audible[0] - round(0.022 * RATE))
    last = min(samples.size, audible[-1] + round(0.075 * RATE))
    samples = samples[first:last].copy()
    samples *= 0.105 / max(0.001, np.sqrt(np.mean(samples**2)))
    peak = np.max(np.abs(samples))
    samples *= min(10 ** (gain / 20), 0.65 / peak)
    fade = round(0.008 * RATE)
    samples[:fade] *= np.linspace(0, 1, fade)
    samples[-fade:] *= np.linspace(1, 0, fade)
    return samples


def narration(voice: IndicVoice, style: str) -> tuple[np.ndarray, list[dict]]:
    speaker, speeds, gains, starts = TAKES[style]
    track = np.zeros(round(DURATION * RATE))
    captions = []
    for index, (beat, speed, gain, start) in enumerate(zip(BEATS, speeds, gains, starts, strict=True)):
        line = beat["line"]
        speech = spoken_line(voice, line, speaker, speed, gain, seed=100 + index)
        first = round(start * RATE)
        last = first + speech.size
        end = last / RATE
        if last > track.size or (captions and captions[-1]["end"] > start):
            raise ValueError(f"Voice take {style!r} has overlapping or out-of-range dialogue")
        track[first:last] = speech
        captions.append({"start": start, "end": round(end, 3), "text": line})
        print(f"{style:14} {start:5.2f}–{end:5.2f} {line}")
    return track, captions


def hit(time: np.ndarray, start: float, decay: float, partials: list[tuple[float, float]]) -> np.ndarray:
    age = np.maximum(0, time - start)
    envelope = np.minimum(1, age * 720) * np.exp(-decay * age)
    return envelope * sum(level * np.sin(2 * np.pi * hz * age) for hz, level in partials)


def soundtrack() -> tuple[np.ndarray, np.ndarray]:
    time = np.arange(round(DURATION * RATE)) / RATE
    lock = BEATS[2]["start"] / FPS
    release = BEATS[3]["start"] / FPS

    # Short brass-like strikes sit over lower tones. The bed cuts before the lock.
    damp = 1 - np.clip((time - (lock - 0.14)) / 0.12, 0, 1)
    damp += 0.78 * np.clip((time - release) / 0.34, 0, 1)
    fade_in = np.clip(time / 0.95, 0, 1)
    fade_out = np.clip((DURATION - time) / 0.68, 0, 1)
    bass = 0.040 * np.sin(2 * np.pi * 73.42 * time) + 0.012 * np.sin(2 * np.pi * 146.83 * time)
    air = sum(0.007 * np.sin(2 * np.pi * hz * time + 0.3 * np.sin(time * 1.3)) for hz in [110.0, 174.61, 220.0])
    return_chord = np.clip((time - APPROVAL) / 1.05, 0, 1)
    harmony = return_chord * sum(0.012 * np.sin(2 * np.pi * hz * time) for hz in [130.81, 164.81, 220.0, 261.63])
    music = np.column_stack([bass + 0.7 * air + harmony, 0.9 * bass + air + 0.8 * harmony])
    music *= (fade_in * fade_out * damp)[:, None]
    for start, frequency in [(0, 293.66), (1.61, 220), (3, 261.63), (4.48, 174.61), (8, 220), (10.74, 261.63), (12.1, 349.23)]:
        note = hit(time, start, 3.5, [(frequency, 0.045), (frequency * 2.014, 0.013), (frequency * 3.91, 0.008)])
        music += np.column_stack([note, 0.8 * np.roll(note, 157)])

    latch = hit(time, lock, 18, [(81, 0.24), (203, 0.076), (717, 0.05), (1383, 0.035)])
    latch += hit(time, lock + 0.043, 33, [(119, 0.15), (977, 0.045), (2154, 0.04)])
    approve = hit(time, APPROVAL, 5.8, [(523.25, 0.095), (1047.1, 0.030), (1558.8, 0.015)])
    accept = hit(time, APPROVAL + 0.15, 4.0, [(659.25, 0.104), (1318.7, 0.026), (1986, 0.010)])
    cues = np.column_stack([latch + approve + 0.8 * accept, latch + 0.8 * approve + accept])
    return music, cues


def timestamp(seconds: float, marker: str) -> str:
    minutes, remaining = divmod(round(seconds * 1000), 60_000)
    whole, fraction = divmod(remaining, 1000)
    return f"00:{minutes:02}:{whole:02}{marker}{fraction:03}"


def write_captions(captions: list[dict]) -> None:
    props = {"captions": captions, "withAudio": True}
    (OUTPUT / "props.json").write_text(json.dumps(props, indent=2) + "\n")
    for extension, marker in [("srt", ","), ("vtt", ".")]:
        content = ["WEBVTT\n"] if extension == "vtt" else []
        for index, caption in enumerate(captions, 1):
            content.extend([
                str(index),
                f"{timestamp(caption['start'], marker)} --> {timestamp(caption['end'], marker)}",
                caption["text"],
                "",
            ])
        (OUTPUT / f"har-gram-hisab-pilot.{extension}").write_text("\n".join(content) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path, help="Directory holding the Indic Tiny TTS English ONNX export")
    args = parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    music, cues = soundtrack()
    voice = IndicVoice(args.model)
    for style in TAKES:
        dialogue, captions = narration(voice, style)
        write_wav(OUTPUT / f"voice-{style}.wav", dialogue)
        if style == "documentary":
            write_wav(ASSETS / "dialogue.wav", dialogue)
            write_wav(ASSETS / "music.wav", music)
            write_wav(ASSETS / "sound-cues.wav", cues)
            mixed = 0.84 * (dialogue[:, None] * 1.38 + music + cues)
            write_wav(ASSETS / "mix.wav", mixed)
            write_captions(captions)


if __name__ == "__main__":
    main()
