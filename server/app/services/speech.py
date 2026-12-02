"""Speech-to-text and the interviewer's voice, behind the same provider switch as llm.py
(`openai` | `fake`).

Audio is transcribed in memory and never stored or logged (privacy, brief §4).
"""

import asyncio
import base64
import time
import uuid
from collections.abc import AsyncGenerator, AsyncIterator

import openai
from websockets.exceptions import WebSocketException

from app.config import get_settings
from app.services.llm import LLMError, Usage, _client, _record_usage, with_retries

MAX_AUDIO_BYTES = 10 * 1024 * 1024
VOICE_TIMEOUT_SECONDS = 10  # silence longer than this: the browser's voice is better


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


async def synthesize(text: str, *, user_id: uuid.UUID | None = None) -> AsyncIterator[bytes] | None:
    """`text` as a stream of raw PCM audio, or None with the fake provider (the browser speaks).

    Waits for the first chunk, so a voice that is down raises LLMError here, before the HTTP
    response has started. Uses the Realtime API because OpenAI retires every /audio/speech model
    on 2027-01-06."""
    if get_settings().llm_provider == "fake":
        return None
    chunks = _speak(text, user_id)
    first = await anext(chunks)

    async def stream() -> AsyncIterator[bytes]:
        try:
            yield first
            async for chunk in chunks:
                yield chunk
        finally:
            await chunks.aclose()  # closes the OpenAI connection if the listener left

    return stream()


async def _speak(text: str, user_id: uuid.UUID | None) -> AsyncGenerator[bytes]:
    """One short Realtime session: send the text, yield the audio as it is generated."""
    settings = get_settings()
    model = settings.openai_voice_model
    start = time.perf_counter()
    failure = LLMError("The interviewer's voice is unavailable")
    try:
        async with _client().realtime.connect(model=model) as connection:
            await connection.session.update(
                session={
                    "type": "realtime",
                    "output_modalities": ["audio"],
                    "instructions": _VOICE_INSTRUCTIONS,
                    "audio": {
                        "output": {
                            # 24 kHz, 16-bit, mono: the client (liveAudio.ts) assumes the same
                            "format": {"type": "audio/pcm", "rate": 24000},
                            "voice": settings.openai_voice,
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
            events = aiter(connection)
            spoke = False
            while True:
                event = await asyncio.wait_for(anext(events, None), VOICE_TIMEOUT_SECONDS)
                if event is None or event.type == "error":
                    raise failure
                if event.type == "response.output_audio.delta":
                    spoke = True
                    yield base64.b64decode(event.delta)
                elif event.type == "response.done":
                    if event.response.status != "completed" or not spoke:
                        raise failure
                    usage = event.response.usage
                    break
    except (openai.OpenAIError, WebSocketException, OSError) as exc:  # includes TimeoutError
        raise failure from exc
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
