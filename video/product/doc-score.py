"""Produce the original instrumental score and Foley for the documentary cuts.

Run python doc-score.py [impact|walkthrough] after synthesizing the documentary voice.
All cue positions come from timed speech in out/doc. No sample packs or web services.
"""

import argparse
import itertools
import json
import math
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent / "out/doc"
RATE = 24000
TAU = 2 * np.pi


@lru_cache(maxsize=256)
def note(kind, pitch):
    """Synthesize a small acoustic ensemble. Durations include the natural release."""
    duration = {
        "felt": 1.32,
        "air": 2.74,
        "strings": 1.8,
        "bass": 0.94,
        "kick": 0.32,
        "shaker": 0.09,
        "rim": 0.18,
    }[kind]
    t = np.arange(round(RATE * duration)) / RATE
    f = 440 * 2 ** ((pitch - 69) / 12)
    phase = t * TAU * f
    noise = np.random.default_rng(71 + pitch).standard_normal(len(t))
    if kind == "felt":
        # Rounded struck mallet with a rapidly fading, inharmonic bell partial.
        signal = np.sin(phase) + 0.37 * np.exp(-7 * t) * np.sin(phase * 2.01)
        signal += 0.12 * np.sin(phase * 4.17) * np.exp(-13 * t)
        signal *= (1 - np.exp(-230 * t)) * np.exp(-4.2 * t)
    elif kind == "air":
        signal = np.sin(phase + 0.14 * np.sin(TAU * 2.5 * t)) + 0.3 * np.sin(
            phase * 1.003
        )
        signal *= np.sin(np.pi * t / duration) ** 1.4
    elif kind == "strings":
        signal = (
            np.sin(phase) + 0.37 * np.sin(phase * 1.998) + 0.19 * np.sin(phase * 3.004)
        )
        signal *= (1 - np.exp(-140 * t)) * np.exp(-3.6 * t)
    elif kind == "bass":
        signal = (
            (np.sin(phase) + 0.25 * np.sin(phase * 2))
            * (1 - np.exp(-70 * t))
            * np.exp(-3.5 * t)
        )
    elif kind == "kick":
        signal = np.sin(TAU * (54 * t + 2.4 * (1 - np.exp(-42 * t)))) * np.exp(-17 * t)
    elif kind == "shaker":
        signal = (
            np.diff(noise, prepend=0)
            * np.sin(np.pi * t / duration) ** 1.5
            * np.exp(-42 * t)
        )
    else:
        signal = (0.35 * noise + np.sin(phase) + 0.4 * np.sin(phase * 1.8)) * np.exp(
            -42 * t
        )
    return signal * np.minimum(1, t * 650) * np.minimum(1, (duration - t) * 30)


def place(stem, start, samples, level, pan=0):
    i = round(start * RATE)
    if i < 0 or i >= len(stem):
        return
    segment = stem[i : i + len(samples)]
    audio = samples[: len(segment)] * level
    segment[:, 0] += math.sqrt(1 - pan) * audio
    segment[:, 1] += math.sqrt(1 + pan) * audio


def draw_score(duration, events, short):
    bed = np.zeros((RATE * duration, 2), dtype=np.float32)
    # E-minor opening resolves into a warm G-major add-nine progression.
    chords = [
        (40, 55, 59, 62, 66),
        (36, 55, 60, 64, 67),
        (43, 55, 59, 62, 69),
        (38, 54, 57, 62, 64),
    ]
    beat = 60 / (112 if short else 104)
    reveal, reject, blocked, release = (
        events[k] for k in ("reveal", "reject", "blocked", "release")
    )
    for bar in range(
        -math.ceil(reveal / (4 * beat)), math.ceil((duration - reveal) / (4 * beat))
    ):
        at = reveal + bar * 4 * beat
        root, *harmony = chords[(bar + 2) % 4]
        opening = at < reveal - 0.001
        tension = events["proposal"] <= at < release
        if tension:
            root, *harmony = chords[0 if bar % 2 else 3]
        if at + 4 * beat >= duration - 1.5:
            root, *harmony = chords[2]
        for n, pitch in enumerate(harmony[:3]):
            place(bed, at + n * 0.045, note("air", pitch - 12), 0.007, (n - 1) * 0.42)
        for n in range(4):
            pos = at + beat * n
            if not opening and pos < duration - 2:
                place(bed, pos, note("kick", 0), 0.055 if n == 0 else 0.03)
                place(bed, pos + beat * 0.49, note("shaker", n), 0.013, 0.3 * (-1) ** n)
                if n in [1, 3] and not tension:
                    place(bed, pos + 0.016, note("rim", 73), 0.011, -0.15)
            if n == 0 or (n == 2 and not opening):
                place(bed, pos, note("bass", root), 0.043)
        # Rotating syncopations and rests keep the melody out of the dialogue.
        pattern = (
            ((0, 1), (1.5, 2), (2, 0), (3.5, 3))
            if bar % 2 == 0
            else ((0.5, 2), (1, 1), (2.5, 0))
        )
        if opening or tension or bar % 8 == 7:
            pattern = pattern[:2]
        for i, (delay, voice) in enumerate(pattern):
            pos = at + delay * beat
            if pos < duration - 2:
                cue = note("strings" if bar % 4 == 1 else "felt", harmony[voice])
                place(
                    bed,
                    pos,
                    cue,
                    0.025 if not tension else 0.015,
                    -0.3 if i % 2 else 0.3,
                )
                place(bed, pos + beat * 0.75, cue, 0.005, 0.38 if i % 2 else -0.38)
    for offset, pitch in [(0, 67), (0.28, 71), (0.54, 74), (0.91, 79)]:
        place(
            bed,
            duration - 2.02 + offset,
            note("felt", pitch),
            0.036,
            offset * 0.55 - 0.24,
        )
    # Drop music before rejection and hold near-silence through the lock.
    envelope = [
        (0, 0.20),
        (0.65, 0.73),
        (reveal - 0.38, 0.64),
        (reveal + 0.20, 1),
        (reject - 0.35, 0.9),
        (reject, 0.11),
        (blocked - 0.1, 0),
        (release, 0),
        (release + 0.86, 0.86),
        (duration - 2.4, 0.95),
        (duration - 0.85, 1),
        (duration, 0),
    ]
    for (s, x), (e, y) in itertools.pairwise(envelope):
        segment = bed[round(s * RATE) : round(e * RATE)]
        segment *= np.linspace(x, y, len(segment), dtype=np.float32)[:, None]
    return bed


def timed_events(chapters, short):
    cues = [cap for ch in chapters for cap in ch["captions"]]
    # Match across adjacent captions (the editor may split a sentence at a pause).
    words = [
        (word, cap) for cap in cues for word in re.findall(r"\w+", cap["text"].lower())
    ]

    def when(phrase, end=False):
        tokens = phrase.lower().split()
        for i in range(len(words)):
            if [v[0] for v in words[i : i + len(tokens)]] == tokens:
                return float(
                    words[i + len(tokens) - 1 if end else i][1][
                        "end" if end else "start"
                    ]
                )
        raise ValueError(f"Missing Foley anchor: {phrase}")

    result = {
        "reveal": when("Introducing") if short else when("Our WhatsApp"),
        "chat": when("WhatsApp"),
        "ring": when("For rural artisans") if short else when("What if a rural"),
        "keys": when("keypad" if short else "Ramesh chooses"),
        "save": when("Choose Telugu" if short else "selecting Telugu", end=True),
        "proposal": when("jeweller proposes"),
        "reject": when("karigar rejects"),
        "blocked": when(
            "settlement blocked" if short else "settlement remains blocked"
        ),
        "release": when("Neither party" if short else "The system does"),
        "approve": when("Humans retain" if short else "now both parties agree"),
        "verify": when("verifiable" if short else "receipt verification", end=True),
    }
    if not short:
        result.update(
            draft=when("new job work"),
            submit=when("The jeweller approves"),
            pin=when("Just PIN"),
            saved=when("remembers his language", end=True),
        )
    return result


def draw_foley(duration, events):
    stem = np.zeros((duration * RATE, 2), dtype=np.float32)

    def chime(name, pitches, level=0.070, gap=0.118):
        for n, pitch in enumerate(pitches):
            place(
                stem,
                events[name] + gap * n,
                note("felt", pitch),
                level,
                (-0.13, 0.13)[n % 2],
            )

    def tone(start, length, hz, gain, decay=0):
        t = np.arange(round(length * RATE)) / RATE
        sound = sum(np.sin(TAU * t * f) for f in hz) * gain
        sound *= (
            np.minimum(t * 180, 1)
            * np.minimum((length - t) * 90, 1)
            * np.exp(-t * decay)
        )
        place(stem, start, sound, 1)

    chime("chat", [74, 79])
    chime("save", [71, 78], 0.06)
    if "draft" in events:
        chime("draft", [67, 71], 0.042)
        chime("saved", [79], 0.055)
        chime("submit", [62], 0.075)
        tone(events["pin"], 0.075, [770, 1336], 0.023)
    for n, pair in enumerate(([697, 1477], [770, 1209])):
        tone(events["keys"] + 0.125 * n, 0.069, pair, 0.019)
        tone(events["ring"] + 0.20 * n, 0.157, [440, 480], 0.028, 3)
    chime("proposal", [62, 67], 0.048)
    chime("reject", [69, 62], 0.047, 0.145)
    # Two detents and a resonating latch. Muted metal rather than an alarm.
    for n, freq in enumerate(([82, 164, 719], [126, 219, 1645])):
        at = events["blocked"] + 0.043 * n
        tone(at, 0.26, freq, 0.095, 19 + n * 12)
        place(stem, at, note("rim", 61 + 5 * n), 0.042)
    chime("approve", [67, 71, 74], 0.072)
    chime("verify", [74, 79], 0.065)
    return stem


def save(filename, audio):
    assert np.max(np.abs(audio)) < 1
    with wave.open(str(filename), "wb") as w:
        w.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        w.writeframes((audio * 32767).astype("<i2").tobytes())


def mix(name):
    duration = {"impact": 75, "walkthrough": 300}[name]
    chapters = json.loads((ROOT / f"{name}.json").read_text())
    events = timed_events(chapters, name == "impact")
    (ROOT / f"{name}-cues.json").write_text(json.dumps(events, indent=2) + "\n")
    music, effects = ROOT / f"{name}-music.wav", ROOT / f"{name}-foley.wav"
    save(music, draw_score(duration, events, name == "impact"))
    save(effects, draw_foley(duration, events))
    # The pre-levelled mono narrator is centered, with the score in stereo behind her.
    output = ROOT / f"{name}-mix.wav"
    inputs = ["-i", str(ROOT / f"{name}.wav"), "-i", str(music), "-i", str(effects)]
    filters = (
        "[0:a]aresample=24000,pan=stereo|c0=c0|c1=c0[vox];"
        "[vox][1:a][2:a]amix=inputs=3:normalize=0:duration=first,"
    )
    command = ["ffmpeg", "-nostdin", "-y", "-v", "info", *inputs, "-filter_complex"]
    params = "loudnorm=I=-16:TP=-2:LRA=11:print_format=json"
    scan = subprocess.run(
        [*command, filters + params, "-f", "null", "-"], check=True, capture_output=True
    )
    info = json.JSONDecoder().raw_decode("{" + scan.stderr.decode().rsplit("{", 1)[1])[
        0
    ]
    params += (
        f":measured_I={info['input_i']}:measured_TP={info['input_tp']}:measured_LRA={info['input_lra']}"
        f":measured_thresh={info['input_thresh']}:offset={info['target_offset']}:linear=true"
    )
    final = filters + params + f",aresample=48000,apad,atrim=duration={duration}"
    mixdown = subprocess.run(
        [*command, final, "-c:a", "pcm_s16le", str(output)],
        check=True,
        capture_output=True,
    )
    result = json.JSONDecoder().raw_decode(
        "{" + mixdown.stderr.decode().rsplit("{", 1)[1]
    )[0]
    print(name, result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("films", nargs="*", default=["impact", "walkthrough"])
    for film in parser.parse_args().films:
        mix(film)
