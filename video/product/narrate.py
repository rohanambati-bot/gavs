"""Render the two English scripts locally with a Piper model supplied by the editor."""

import json
import sys
from pathlib import Path

from piper import PiperVoice


def main() -> None:
    project = Path(__file__).resolve().parent
    voice = PiperVoice.load(sys.argv[1])
    scripts = json.loads((project / "scripts.json").read_text())
    directory = project / "public" / "audio"
    directory.mkdir(parents=True, exist_ok=True)
    import wave

    for film, sections in scripts.items():
        for index, section in enumerate(sections, 1):
            # Keep display spelling in the script, guide spoken proper names.
            spoken = section.replace("Har Gram Hisab", "Hur Graam Hisaab").replace("karigar", "kaarigar")
            with wave.open(str(directory / f"{film}-{index:02}.wav"), "wb") as stream:
                voice.synthesize_wav(spoken, stream)
            print(f"{film}-{index:02}", flush=True)


if __name__ == "__main__":
    main()
