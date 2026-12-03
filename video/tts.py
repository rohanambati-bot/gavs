"""Voiceover for the Quick intro, one Sarvam Bulbul call per line (so one line can be re-recorded alone).
Run from backend/:  uv run python ../video/tts.py quick en kn hi te   (skips lines that already exist; --force redoes them)
Characters go through the app's own meter, so the 25,000 cap stays honest. Nothing here prints a key."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path.cwd()))
from script import lines, spoken  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import make_engine  # noqa: E402
from app.integrations.sarvam import CharMeter, SarvamClient  # noqa: E402

OUT = Path(__file__).resolve().parent / "build"
# pace, pitch, loudness per line (docs/INTRO_SCRIPT.md, Delivery table). Quick: one steady register.
QUICK = {1: (0.95, 0.0, 0.95), 6: (0.95, 0.0, 1.1)}
STEADY = (1.0, 0.0, 1.0)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    kind, langs = args[0], args[1:]
    title = {"quick": "Quick intro", "full": "Full story"}[kind]
    s = Settings()
    engine = make_engine(s.database_url)
    meter = CharMeter(engine, s)
    s.sarvam_tts_speaker = "aditya"  # the chosen narrator for every language
    for lg in ("en", "hi", "kn", "te"):
        setattr(s, f"sarvam_tts_speaker_{lg}", None)
    client = SarvamClient(s, meter=meter)
    before = meter.used()
    for lang in langs:
        d = OUT / lang / kind
        d.mkdir(parents=True, exist_ok=True)
        for row in lines(lang, title):
            f = d / f"{row['n']:02d}.wav"
            if f.exists() and not force:
                continue
            pace, pitch, loud = QUICK.get(row["n"], STEADY) if kind == "quick" else STEADY
            f.write_bytes(client.synthesize(spoken(row["text"]), language=lang, sample_rate=24000,
                                            pace=pace, pitch=pitch, loudness=loud))
            print(lang, kind, row["n"], len(spoken(row["text"])), "chars")
    after = meter.used()
    print("characters used this run:", after[1] - before[1], "| total now", after[1], "of", s.sarvam_total_char_cap)


if __name__ == "__main__":
    main()
