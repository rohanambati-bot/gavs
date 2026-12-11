"""File storage for scale photos and voice notes. Local disk by default; the interface is small
enough to back with Supabase Storage or S3 without touching callers."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from pathlib import Path

IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/wav": "wav",
               "audio/x-wav": "wav", "audio/mp4": "m4a"}


class UploadRejected(ValueError):
    pass


def _magic_ok(data: bytes, content_type: str) -> bool:
    """Do the bytes look like what the client says they are? Stops HTML or scripts posing as photos."""
    if content_type == "image/jpeg":
        return data[:3] == b"\xff\xd8\xff"
    if content_type == "image/png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    if content_type == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if content_type in ("audio/wav", "audio/x-wav"):
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if content_type == "audio/webm":
        return data[:4] == b"\x1a\x45\xdf\xa3"
    if content_type == "audio/ogg":
        return data[:4] == b"OggS"
    if content_type == "audio/mpeg":
        # ID3 metadata or a frame header with a supported MPEG version and layer.
        return ((len(data) >= 10 and data.startswith(b"ID3")) or
                (len(data) >= 4 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
                 and data[1] & 0x18 != 0x08 and data[1] & 0x06 != 0))
    if content_type == "audio/mp4":
        return len(data) >= 16 and data[4:8] == b"ftyp" and 16 <= int.from_bytes(data[:4], "big") <= len(data)
    return False


@dataclass
class Stored:
    path: str
    sha256: str
    size: int
    content_type: str


class LocalStorage:
    def __init__(self, root: Path, max_bytes: int):
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes, content_type: str, *, kind: str) -> Stored:
        ctype = (content_type or "").split(";")[0].strip().lower()
        allowed = IMAGE_TYPES if kind in {"scale_photo", "assay_slip"} else AUDIO_TYPES
        if ctype not in allowed:
            raise UploadRejected(f"unsupported file type {ctype or 'unknown'}")
        if not data:
            raise UploadRejected("empty file")
        if len(data) > self.max_bytes:
            raise UploadRejected("file is too large")
        if not _magic_ok(data, ctype):
            raise UploadRejected("file content does not match its type")
        name = f"{kind}/{secrets.token_hex(12)}.{allowed[ctype]}"
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return Stored(path=name, sha256=hashlib.sha256(data).hexdigest(), size=len(data), content_type=ctype)

    def read(self, path: str) -> bytes:
        target = (self.root / path).resolve()
        if self.root.resolve() not in target.parents:
            raise UploadRejected("bad path")
        return target.read_bytes()
