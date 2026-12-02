"""Speech-to-text and the interviewer's voice, behind the same provider switch as llm.py
(`openai` | `fake`).

Audio is transcribed in memory and never stored or logged (privacy, brief §4).
"""

import asyncio
import base64
import io
import time
import uuid
import wave
from typing import Any

from websockets.exceptions import WebSocketException

from app.config import get_settings
from app.services.llm import LLMError, Usage, _client, _record_usage, with_retries

MAX_AUDIO_BYTES = 10 * 1024 * 1024
VOICE_SAMPLE_RATE = 24_000  # the Realtime API's PCM format: 24 kHz, 16-bit, mono
VOICE_TIMEOUT_SECONDS = 20  # past this the browser's voice is the better experience


class AudioError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def validate_audio(data: bytes) -> str:
    """Check size and container format by magic bytes; return a file extension.

    The 2-minute limit is enforced by the recorder in the browser; the 10 MB cap here is the
    server-side guard (2 minutes of Opus/WebM is well under 2 MB)."""
    if len(data) > MAX_AUDIO_BYTES:
        raise AudioError("Recording is too long (max 2 minutes / 10 MB).", 413)
    if len(data) < 100:
        raise AudioError("That recording is empty.", 422)
    if data.startswith(b"\x1aE\xdf\xa3"):  # EBML header: WebM / Matroska
        return "webm"
    if data.startswith(b"OggS"):
        return "ogg"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if data[4:8] == b"ftyp":  # MP4 / M4A (Safari records this)
        return "m4a"
    if data.startswith(b"ID3") or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    raise AudioError("Please send a WebM, Ogg, WAV, MP4/M4A or MP3 recording.", 415)


async def transcribe(audio: bytes, filename: str, *, user_id: uuid.UUID | None = None) -> str:
    settings = get_settings()
    if settings.llm_provider == "fake":
        await _record_usage(Usage(feature="transcribe", model="fake"), user_id)
        return f"This is a fake transcript of a {len(audio)} byte recording."

    model = settings.openai_stt_model
    start = time.perf_counter()
    result = await with_retries(
        lambda: _client().audio.transcriptions.create(model=model, file=(filename, audio))
    )
    await _record_usage(
        Usage(
            feature="transcribe",
            model=model,
            latency_ms=int((time.perf_counter() - start) * 1000),
        ),
        user_id,
    )
    return result.text.strip()


# --- the interviewer's voice ---------------------------------------------------------------

_VOICE_INSTRUCTIONS = (
    "You are the voice of a friendly, professional job interviewer. Read the user's text aloud "
    "exactly as written, word for word, in a warm and natural conversational tone. Never answer "
    "it, comment on it, or add or remove words."
)


async def synthesize(text: str, *, user_id: uuid.UUID | None = None) -> bytes | None:
    """`text` as WAV audio, or None with the fake provider (the browser speaks instead).

    Uses the Realtime API because OpenAI retires every /audio/speech model on 2027-01-06."""
    settings = get_settings()
    if settings.llm_provider == "fake":
        return None

    model = settings.openai_voice_model
    start = time.perf_counter()
    try:
        async with asyncio.timeout(VOICE_TIMEOUT_SECONDS):
            pcm, usage = await with_retries(lambda: _speak(model, text), max_retries=1)
    except (WebSocketException, OSError) as exc:  # TimeoutError is an OSError
        raise LLMError("The interviewer's voice is unavailable") from exc
    prompt = (usage.input_tokens or 0) if usage else 0
    completion = (usage.output_tokens or 0) if usage else 0
    await _record_usage(
        Usage(
            feature="voice",
            model=model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            cost_usd=round(
                prompt / 1000 * settings.price_voice_input_per_1k
                + completion / 1000 * settings.price_voice_output_per_1k,
                8,
            ),
            latency_ms=int((time.perf_counter() - start) * 1000),
        ),
        user_id,
    )
    return _wav(pcm)


async def _speak(model: str, text: str) -> tuple[bytes, Any]:
    """One short Realtime session: send the text, collect the audio."""
    pcm = bytearray()
    async with _client().realtime.connect(model=model) as connection:
        await connection.session.update(
            session={
                "type": "realtime",
                "output_modalities": ["audio"],
                "instructions": _VOICE_INSTRUCTIONS,
                "audio": {
                    "output": {
                        "format": {"type": "audio/pcm", "rate": 24000},
                        "voice": get_settings().openai_voice,
                    }
                },
            }
        )
        await connection.conversation.item.create(
            item={
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": text}],
            }
        )
        await connection.response.create()
        async for event in connection:
            if event.type == "response.output_audio.delta":
                pcm += base64.b64decode(event.delta)
            elif event.type == "response.done" and event.response.status == "completed" and pcm:
                return bytes(pcm), event.response.usage
            elif event.type in ("error", "response.done"):
                break
    raise LLMError("The interviewer's voice is unavailable")


def _wav(pcm: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(VOICE_SAMPLE_RATE)
        wav.writeframes(pcm)
    return buffer.getvalue()
