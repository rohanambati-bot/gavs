import json
from pathlib import Path

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "stream"


def fx(name: str) -> str:
    """A media-stream frame (start, media, dtmf, ...) in the JSON shape the browser phone sends."""
    return (FIX / name).read_text().strip()


__all__ = ["fx", "json"]
