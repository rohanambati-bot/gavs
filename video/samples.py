"""Short voice samples (Full beat 3) per speaker per language, into docs/voice-samples/. Run from backend/."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path.cwd()))
from script import lines, spoken
from app.config import Settings
from app.db import make_engine
from app.integrations.sarvam import CharMeter, SarvamClient

SPEAKERS = sys.argv[1:] or ["shubh", "priya", "aditya"]
s = Settings(); meter = CharMeter(make_engine(s.database_url), s); c = SarvamClient(s, meter=meter)
before = meter.used()[1]
out = Path(__file__).resolve().parents[1] / "docs" / "voice-samples"
for lang in ("en", "hi", "kn", "te"):
    text = spoken([r for r in lines(lang, "Full story") if r["n"] == 3][0]["text"])
    for sp in SPEAKERS:
        setattr(s, f"sarvam_tts_speaker_{lang}", None); s.sarvam_tts_speaker = sp
        f = out / f"{lang}-{sp}.wav"
        if not f.exists():
            f.write_bytes(c.synthesize(text, language=lang, sample_rate=24000, pace=1.0, pitch=0.0, loudness=1.0)); print(lang, sp, "ok")
print("characters used:", meter.used()[1] - before, "total", meter.used()[1])
