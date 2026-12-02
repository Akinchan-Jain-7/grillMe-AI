"""Speech-to-text behind the same provider switch as llm.py (`openai` | `fake`).

Audio is transcribed in memory and never stored or logged (privacy, brief §4).
"""

import time
import uuid

from app.config import get_settings
from app.services.llm import Usage, _client, _record_usage, with_retries

MAX_AUDIO_BYTES = 10 * 1024 * 1024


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
