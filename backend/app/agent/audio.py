"""Phone audio helpers with no native dependencies: G.711 mu-law, WAV, resampling and a small
energy-based end-of-utterance detector for 8 kHz telephone streams."""

from __future__ import annotations

import io
import math
import wave
from array import array

_BIAS = 0x84
_CLIP = 32635


def _ulaw_to_linear(u: int) -> int:
    u = ~u & 0xFF
    sign = u & 0x80
    exponent = (u >> 4) & 0x07
    mantissa = u & 0x0F
    sample = (((mantissa << 3) + _BIAS) << exponent) - _BIAS
    return -sample if sign else sample


def _linear_to_ulaw(sample: int) -> int:
    sign = 0x80 if sample < 0 else 0
    sample = min(abs(sample), _CLIP) + _BIAS
    exponent, mask = 7, 0x4000
    while exponent > 0 and not sample & mask:
        exponent -= 1
        mask >>= 1
    mantissa = (sample >> (exponent + 3)) & 0x0F
    return ~(sign | (exponent << 4) | mantissa) & 0xFF


_DECODE = array("h", [_ulaw_to_linear(i) for i in range(256)])
_ENCODE = bytes(_linear_to_ulaw(i - 32768) for i in range(65536))


def ulaw_to_pcm16(data: bytes) -> bytes:
    out = array("h", (_DECODE[b] for b in data))
    return out.tobytes()


def pcm16_to_ulaw(pcm: bytes) -> bytes:
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    return bytes(_ENCODE[s + 32768] for s in samples)


def resample(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    if src_rate == dst_rate:
        return pcm
    src = array("h")
    src.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if not src:
        return b""
    n = int(len(src) * dst_rate / src_rate)
    ratio = src_rate / dst_rate
    out = array("h", [0] * n)
    last = len(src) - 1
    for i in range(n):
        pos = i * ratio
        j = int(pos)
        frac = pos - j
        a = src[j]
        b = src[j + 1] if j < last else a
        out[i] = int(a + (b - a) * frac)
    return out.tobytes()


def wav_wrap(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_unwrap(data: bytes) -> tuple[bytes, int]:
    """WAV bytes -> (mono PCM16, sample rate)."""
    with wave.open(io.BytesIO(data), "rb") as w:
        rate, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
        frames = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError("expected 16-bit audio")
    if channels == 2:
        stereo = array("h")
        stereo.frombytes(frames)
        frames = array("h", ((stereo[i] + stereo[i + 1]) // 2 for i in range(0, len(stereo) - 1, 2))).tobytes()
    return frames, rate


def rms(pcm: bytes) -> float:
    s = array("h")
    s.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if not s:
        return 0.0
    return math.sqrt(sum(x * x for x in s) / len(s))


class EndOfUtterance:
    """Feeds 8 kHz PCM16; returns a full utterance once the speaker has paused long enough."""

    FRAME = 160  # 20 ms at 8 kHz

    def __init__(self, threshold: float = 450.0, min_speech_ms: int = 300, silence_ms: int = 700,
                 max_ms: int = 15_000):
        self.threshold = threshold
        self.min_speech = min_speech_ms // 20
        self.silence = silence_ms // 20
        self.max_frames = max_ms // 20
        self._buf = bytearray()
        self._utt = bytearray()
        self._speech = 0
        self._quiet = 0

    def feed(self, pcm: bytes) -> bytes | None:
        self._buf.extend(pcm)
        step = self.FRAME * 2
        while len(self._buf) >= step:
            frame = bytes(self._buf[:step])
            del self._buf[:step]
            loud = rms(frame) > self.threshold
            if loud:
                self._speech += 1
                self._quiet = 0
            elif self._speech:
                self._quiet += 1
            if self._speech:
                self._utt.extend(frame)
            frames = len(self._utt) // step
            if self._speech >= self.min_speech and (self._quiet >= self.silence or frames >= self.max_frames):
                out = bytes(self._utt)
                self.reset()
                return out
            if not self._speech:
                self._utt.clear()
        return None

    def reset(self) -> None:
        self._utt.clear()
        self._speech = 0
        self._quiet = 0
