"""Speech-to-text behind the same provider switch as llm.py (`openai` | `fake`).

Audio is transcribed in memory and never stored or logged (privacy, brief §4).
"""

import time
import uuid

from app.config import get_settings
from app.services.llm import Usage, _client, _record_usage, with_retries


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
