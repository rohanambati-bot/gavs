"""Transcribe one short owner recording in the selected language using Lyzr Voice."""

import asyncio
import io
import logging
import uuid
import wave
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from livekit import rtc
from sqlalchemy import text

from app.context import AppContext
from app.db import write_begin
from app.integrations.sarvam import SpeechUnavailable

# Native WebRTC diagnostics can include ICE credentials and network addresses.
logging.getLogger("livekit").setLevel(logging.CRITICAL)

RATE = 24_000
SECONDS = 30
MAX_BYTES = RATE * SECONDS * 2 + 4096
LANGUAGES = frozenset({"en", "hi", "kn", "te"})


def available(ctx: AppContext) -> bool:
    return bool(ctx.settings.lyzr_api_key and ctx.settings.lyzr_dictation_enabled)


def read_pcm(data: bytes) -> bytes:
    try:
        with wave.open(io.BytesIO(data)) as wav:
            frames = wav.getnframes()
            format_ok = (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1, RATE, 2)
            if format_ok and 0 < frames <= RATE * SECONDS:
                pcm = wav.readframes(frames)
                if len(pcm) == frames * 2:
                    return pcm
    except (EOFError, wave.Error):
        pass
    raise ValueError("send a mono 24 kHz PCM recording of up to 30 seconds")


def reserve(ctx: AppContext) -> None:
    day = datetime.now(ZoneInfo(ctx.settings.timezone)).date()
    cap = ctx.settings.lyzr_dictation_daily_cap
    with write_begin(ctx.engine) as conn:
        if cap > 0 and conn.execute(text(
            "INSERT INTO request_counts (key, n) VALUES (:key, 1) "
            "ON CONFLICT (key) DO UPDATE SET n = request_counts.n + 1 WHERE request_counts.n < :cap"
        ), {"key": f"lyzr-dictation:{day}", "cap": cap}).rowcount == 1:
            return
    raise SpeechUnavailable("daily dictation limit reached; type the job details")


def agent_config(lang: str) -> dict:
    return {
        "agent_name": "Job dictation",
        "prompt": "Listen to the job details. Wait for the speaker to finish. You have no ledger tools.",
        "conversation_start": {"who": "human"},
        "audio_recording_enabled": False,
        "engine": {
            "kind": "pipeline", "stt": "sarvam/saaras:v4",
            "language": f"{lang}-IN", "llm": "openai/gpt-4o-mini", "tts": "cartesia/sonic-3",
            "voice_id": "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc",
        },
    }


async def publish_audio(session: dict, pcm: bytes) -> None:
    room = rtc.Room()
    try:
        await room.connect(session["livekitUrl"], session["userToken"],
                           options=rtc.RoomOptions(auto_subscribe=False))
        source = rtc.AudioSource(RATE, 1)
        try:
            track = rtc.LocalAudioTrack.create_audio_track("dictation", source)
            options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
            await room.local_participant.publish_track(track, options)
            # Let the remote recognizer subscribe before the first word, then flush its final result.
            silence = bytes(960)
            for _ in range(160):
                await source.capture_frame(rtc.AudioFrame(silence, RATE, 1, 480))
            for offset in range(0, len(pcm), 960):
                frame = pcm[offset:offset + 960]
                await source.capture_frame(rtc.AudioFrame(frame, RATE, 1, len(frame) // 2))
            for _ in range(300):
                await source.capture_frame(rtc.AudioFrame(silence, RATE, 1, 480))
            await source.wait_for_playout()
        finally:
            await source.aclose()
    finally:
        await room.disconnect()


def spoken_text(transcript: dict) -> str:
    parts = []
    for message in transcript.get("chatHistory", []):
        if message.get("role") == "user" and message.get("type") == "message":
            parts.extend(part for part in message.get("content", []) if isinstance(part, str))
    return " ".join(parts).strip()


async def transcribe(ctx: AppContext, pcm: bytes, lang: str) -> str:
    await asyncio.to_thread(reserve, ctx)
    async with httpx.AsyncClient(base_url="https://voice-livekit.studio.lyzr.ai/v1/",
                                 headers={"x-api-key": ctx.settings.lyzr_api_key}, timeout=12) as api:
        try:
            response = await api.post("sessions/start", json={
                "userIdentity": f"dictation-{uuid.uuid4().hex}", "agentConfig": agent_config(lang),
            })
            response.raise_for_status()
            session = response.json()
            try:
                async with asyncio.timeout(55):
                    await publish_audio(session, pcm)
            finally:
                end = await api.post("sessions/end", json={"roomName": session["roomName"]})
                end.raise_for_status()
            async with asyncio.timeout(12):
                for _ in range(5):
                    response = await api.get(f"transcripts/{session['sessionId']}")
                    if response.status_code != 404:
                        response.raise_for_status()
                        result = spoken_text(response.json()["transcript"])
                        if result:
                            return result
                    await asyncio.sleep(1.5)
            return ""
        except Exception:
            # Keep session tokens, upstream error bodies and transcript text out of application errors.
            raise SpeechUnavailable("dictation is unavailable; please try again or type the job details") from None
