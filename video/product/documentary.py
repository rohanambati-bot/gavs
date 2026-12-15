"""Generate offline film dialogue and sample-aligned caption cues using the pilot's take B."""

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "pilot"))
from audio import RATE, TAKES, IndicVoice, encoder, spoken_line, write_wav

SPEAKER = TAKES["documentary"][0]
OUT = ROOT / "out" / "doc"
WORDS = {
    "628": "six hundred and twenty eight",
    "51": "fifty one",
    "53": "fifty three",
    "732": "seven hundred and thirty two",
    "Har Gram Hisab": "Har Graam Hisaab",
    "karigar": "carigar",
    "Karigar": "Carigar",
    "jeweller": "jeweler",
    "Jeweller": "Jeweler",
    "AI": "A I",
    "PIN": "pin",
    "WhatsApp": "WhatsApp",
    "-": " ",
}


def pronounce(s):
    for word, spoken in WORDS.items():
        s = s.replace(word, spoken)
    return s


def estimate(voice, line):
    """Use the same text encoder durations that expand each character to audio frames."""
    text = pronounce(line)
    tokens = np.zeros(2 * len(text) + 1, dtype=np.int64)
    tokens[1::2] = [voice.tokens[f"c:{c}"] for c in text]
    config = voice.config
    profile = config["voices"][SPEAKER]
    _, log_duration, _ = voice.encoder.run(
        None,
        {
            "tokens": tokens[None, :],
            "token_lengths": np.array([tokens.size], dtype=np.int64),
            "language": np.array([config["ids"]["language"]], dtype=np.int64),
            "speaker": np.array([config["ids"]["speakers"][profile]], dtype=np.int64),
            "style": np.array(
                [config["ids"]["styles"][config["synthesis"]["style"]]], dtype=np.int64
            ),
        },
    )
    scale = config["synthesis"]["length_scale"][profile]
    return (
        np.cumsum(np.ceil(np.exp(log_duration.ravel())) * scale)
        * config["vocoder"]["head"]["hop_length"]
        / voice.sample_rate
    )


def plan(voice, chapters, target):
    short = target < 100
    result = []
    for index, chapter in enumerate(chapters):
        lines = re.split(r"(?<=[.!?]) ", chapter)
        parts = []
        for n, line in enumerate(lines):
            pause = 0.30 if short else 0.18
            if n == len(lines) - 1:
                pause = 0.54 if short else 0.40
            if line in (
                "Trust isn't.",
                "The karigar rejects.",
                "Both parties must agree.",
            ):
                pause = 0.63
            if line in ("The settlement remains blocked.", "Settlement blocked."):
                pause = 1.05 if short else 1.50
            if index == len(chapters) - 1 and n == len(lines) - 1:
                pause = 1.10
            pace = 0.96 if len(line.split()) <= 4 else 1.03
            parts.append((line, estimate(voice, line), pause, pace))
        result.append(parts)
    return result


CUTS = {
    "impact": [0, 4.3, 11.5, 24.9, 30, 41.3, 56.1, 65.5, 75],
    "walkthrough": [0, 24, 62, 98, 133, 185, 231, 261, 300],
}


def captions(line, marks, start, end):
    """Place line changes at word boundaries selected from the model's duration sequence."""
    columns = 64
    count = max(1, int(np.ceil(len(line) / columns)))
    groups = []
    last = 0
    for left in reversed(range(1, count)):
        midpoint = last + (len(line) - last) / (left + 1)
        choices = [
            i
            for i in range(last + 1, len(line))
            if line[i] == " "
            and i - last <= columns + 5
            and len(line) - i <= left * (columns + 5)
        ]
        if not choices:
            continue

        def cost(i, midpoint=midpoint):
            if line[i + 1 :].startswith("basic keypad phones"):
                return 0
            return abs(i - midpoint) - (
                9
                if line[i - 1] == ","
                or line[i + 1 :].startswith(("and ", "but ", "while ", "or ", "with "))
                else 0
            )

        pos = min(choices, key=cost)
        groups.append(pos)
        last = pos + 1
    offsets = [0] + [i + 1 for i in groups]
    times = [start]
    for idx in offsets[1:]:
        prefix = pronounce(line[:idx])
        bound = float(marks[2 * len(prefix)] / marks[-1])
        times.append(start + bound * (end - start))
    times.append(end)
    for i, offset in enumerate(offsets):
        yield {
            "start": round(times[i], 3),
            "end": round(times[i + 1], 3),
            "text": line[offset : (offsets + [len(line)])[i + 1]].strip(),
        }


def tempo(samples, ratio):
    if abs(ratio - 1) < 0.01:
        return samples
    data = encoder(
        "-f",
        "f32le",
        "-ar",
        str(RATE),
        "-ac",
        "1",
        "-i",
        "pipe:0",
        "-af",
        f"atempo={ratio:.7f}",
        "-f",
        "f32le",
        "pipe:1",
        data=samples.astype("<f4").tobytes(),
    )
    result = np.frombuffer(data, dtype="<f4").copy()
    result[-480:] *= np.linspace(1, 0, 480)
    return result


def film_audio(voice, name, chapters):
    cuts = CUTS[name]
    track = np.zeros(round(cuts[-1] * RATE), dtype=np.float32)
    sheet = []
    for index, lines in enumerate(plan(voice, chapters, cuts[-1])):
        start, end = cuts[index : index + 2]
        room = end - start
        lead = 0.28 if index == 0 else 0.06
        pauses = sum(g for _, _, g, _ in lines)
        speech = room - pauses - lead
        natural = sum(float(marks[-1]) / pace - 0.13 for _, marks, _, pace in lines)
        # Keep the selected speaker's timbre and share fine timing between
        # the acoustic model and pitch-preserving audio edits.
        pace_scale = min(1.14, (natural / speech) ** 0.62)
        takes = []
        for n, (line, marks, _, pace) in enumerate(lines):
            takes.append(
                spoken_line(
                    voice, pronounce(line), SPEAKER, pace * pace_scale, 0, 100 + n
                )
            )
        ratio = sum(len(a) for a in takes) / (RATE * speech)
        clips = [tempo(a, ratio) for a in takes]
        gap_scale = (room - lead - sum(len(a) for a in clips) / RATE) / pauses
        if not 0.6 <= gap_scale <= 1.4:
            raise RuntimeError(
                f"Cannot accommodate chapter {index + 1} pauses ({gap_scale})"
            )
        print(
            f"{name} ch{index + 1}: {start:.2f}–{end:.2f} model {pace_scale:.3f} tempo {ratio:.3f} gaps {gap_scale:.3f}",
            flush=True,
        )
        cues = []
        pos = round((start + lead) * RATE)
        for (text, marks, pause, _), audio in zip(lines, clips, strict=True):
            stop = pos + len(audio)
            track[pos:stop] = audio
            cues.extend(captions(text, marks, pos / RATE, stop / RATE))
            pos = stop + round(pause * gap_scale * RATE)
        assert abs(pos - end * RATE) <= len(clips) + 1 and cues[-1]["end"] <= end
        assert " ".join(c["text"] for c in cues) == chapters[index]
        sheet.append({"start": start, "end": end, "captions": cues})
    assert np.max(np.abs(track)) < 1
    write_wav(OUT / f"{name}.wav", track)
    (OUT / f"{name}.json").write_text(json.dumps(sheet, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "model",
        type=Path,
        help="Path to the same English Indic Tiny TTS model as pilot/audio.py",
    )
    args = parser.parse_args()
    voice = IndicVoice(args.model)
    OUT.mkdir(parents=True, exist_ok=True)
    for film, chapters in json.loads((ROOT / "scripts.json").read_text()).items():
        film_audio(voice, film, chapters)


if __name__ == "__main__":
    main()
