"""Mock interviews: create, list, stream the next question (SSE), answer, hint, skip,
finish and report. The agent logic lives in services/interviewer.py."""

import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select

from app.deps import DB, CurrentUser, PageParams, get_owned, limit_by_user, paginate
from app.models import InterviewSession, JobDescription, Resume, Turn
from app.schemas import (
    AnswerIn,
    AnswerOut,
    EvaluationOut,
    HintOut,
    InterviewCreate,
    InterviewDetail,
    InterviewOut,
    Page,
    PresetOut,
    Progress,
    ReportOut,
    SharedReportOut,
    ShareOut,
    TurnOut,
)
from app.security import AuthError, create_share_token, decode_share_token
from app.services import interviewer, speech
from app.services.interviewer import InterviewError
from app.services.llm import LLMError

router = APIRouter(prefix="/interviews", tags=["interviews"])
PING_SECONDS = 15.0


def _http(exc: InterviewError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_interview(body: InterviewCreate, user: CurrentUser, db: DB) -> InterviewDetail:
    retry_after = await interviewer.check_daily_limit(db, user.id, user.is_demo)
    if retry_after is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You've reached today's interview limit. Come back tomorrow!",
            headers={"Retry-After": str(retry_after)},
        )
    resume = await get_owned(db, Resume, body.resume_id, user) if body.resume_id else None
    jd = await get_owned(db, JobDescription, body.jd_id, user) if body.jd_id else None
    try:
        config = interviewer.resolve_config(
            body.preset, body.type, body.role, body.difficulty, body.num_questions
        )
        config["live"] = body.live
        session = await interviewer.create_session(db, user.id, config, resume, jd)
    except InterviewError as exc:
        raise _http(exc) from None
    return await _detail(db, session)


@router.get("/shared/{token}")
async def get_shared_report(token: str, db: DB) -> SharedReportOut:
    """Public, read-only view of a report someone chose to share (no login needed).
    Invalid, expired or deleted -> the same 404, so links can't be probed."""
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, "This link is invalid or has expired")
    try:
        session_id = decode_share_token(token)
    except AuthError:
        raise not_found from None
    session = await db.get(InterviewSession, session_id)
    if session is None or session.report is None:
        raise not_found
    return SharedReportOut(
        role=session.role,
        type=session.type,
        finished_at=session.finished_at,
        report=ReportOut(session_id=session.id, **session.report),
    )


@router.get("/presets")
async def list_presets(_: CurrentUser) -> list[PresetOut]:
    """The interview presets from knowledge/presets.json, for the setup screen."""
    return [PresetOut.model_validate(p) for p in interviewer.load_presets().values()]


@router.get("")
async def list_interviews(user: CurrentUser, db: DB, page: PageParams) -> Page[InterviewOut]:
    stmt = (
        select(InterviewSession)
        .where(InterviewSession.user_id == user.id)
        .order_by(InterviewSession.created_at.desc())
    )
    rows, total = await paginate(db, stmt, page)
    items = [InterviewOut.model_validate(r) for r in rows]
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{interview_id}")
async def get_interview(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> InterviewDetail:
    return await _detail(db, await get_owned(db, InterviewSession, interview_id, user))


async def _detail(db: DB, session: InterviewSession) -> InterviewDetail:
    turns = await db.scalars(select(Turn).where(Turn.session_id == session.id).order_by(Turn.index))
    return InterviewDetail(
        **InterviewOut.model_validate(session).model_dump(),
        progress=Progress(**interviewer.progress(session)),
        turns=[TurnOut.model_validate(t) for t in turns],
    )


# --- SSE stream --------------------------------------------------------------------------


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _with_pings(events: AsyncIterator[str], every: float) -> AsyncIterator[str]:
    """Forward events, sending a `ping` whenever nothing was sent for `every` seconds, so
    proxies and load balancers don't close an idle connection."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for item in events:
                await queue.put(item)
        finally:
            await queue.put(None)

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=every)
            except TimeoutError:
                yield _sse("ping", {})
                continue
            if item is None:
                break
            yield item
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@router.get("/{interview_id}/stream")
async def stream_next_question(
    interview_id: uuid.UUID, user: CurrentUser, db: DB
) -> StreamingResponse:
    """Server-Sent Events: `token` chunks of the next question, then `question` (final text,
    turn id, follow-up flag, progress), then `done`. `error` if the AI provider fails."""
    await get_owned(db, InterviewSession, interview_id, user)  # 404 before streaming starts

    async def events() -> AsyncIterator[str]:
        try:
            async for event, data in interviewer.stream_question(db, interview_id, user.id):
                yield _sse(event, data)
        except LLMError:
            yield _sse("error", {"detail": "The AI interviewer is having a moment. Retry."})
        except InterviewError as exc:
            yield _sse("error", {"detail": str(exc)})

    return StreamingResponse(
        _with_pings(events(), PING_SECONDS),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/{interview_id}/speech",
    dependencies=[Depends(limit_by_user("speech", "rate_limit_speech"))],
    responses={200: {"content": {"audio/pcm": {}}}, 204: {"description": "Use the browser voice"}},
    response_class=Response,
)
async def interviewer_speech(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> Response:
    """The interviewer's current line (reaction + question, or the goodbye), streamed
    while it is generated: raw PCM, 24 kHz, 16-bit, mono.
    204 when no AI voice is configured: the client then uses the browser's own voice."""
    session = await get_owned(db, InterviewSession, interview_id, user)
    turn_id = session.state.get("current_turn_id")
    turn = await db.get(Turn, uuid.UUID(turn_id)) if turn_id else None
    try:
        text = interviewer.current_speech(session, turn.question if turn else None)
    except InterviewError as exc:
        raise _http(exc) from None
    user_id = user.id
    await db.commit()  # don't hold a transaction open while the voice is generated
    audio = await speech.synthesize(text, user_id=user_id)
    if audio is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(audio, media_type="audio/pcm", headers=headers)


# --- answering -----------------------------------------------------------------------------


async def _answer(
    db: DB,
    interview_id: uuid.UUID,
    user_id: uuid.UUID,
    text: str,
    skipped: bool,
    mode: str = "text",
) -> AnswerOut:
    try:
        turn, session = await interviewer.submit_answer(
            db, interview_id, user_id, text=text, skipped=skipped, mode=mode
        )
    except InterviewError as exc:
        raise _http(exc) from None
    evaluation = None
    if not interviewer.is_live(session):
        scores = dict(turn.scores or {})
        evaluation = EvaluationOut(
            overall=float(scores.pop("overall", 0.0)),
            citations=list(scores.pop("citations", [])),
            scores={k: int(v) for k, v in scores.items()},
            feedback=(turn.feedback or "").splitlines(),
            ideal_answer=turn.ideal_answer or "",
        )
    return AnswerOut(
        turn_id=turn.id,
        evaluation=evaluation,
        status=session.status,
        progress=Progress(**interviewer.progress(session)),
        transcript=text if mode == "voice" else None,
    )


@router.post(
    "/{interview_id}/answer",
    dependencies=[Depends(limit_by_user("answer", "rate_limit_answer"))],
)
async def answer(interview_id: uuid.UUID, body: AnswerIn, user: CurrentUser, db: DB) -> AnswerOut:
    """Scores the answer and decides what's next. Answering the same question twice: 409."""
    return await _answer(db, interview_id, user.id, body.text, skipped=False)


@router.post(
    "/{interview_id}/answer-audio",
    dependencies=[Depends(limit_by_user("audio", "rate_limit_audio"))],
)
async def answer_audio(
    interview_id: uuid.UUID, file: UploadFile, user: CurrentUser, db: DB
) -> AnswerOut:
    """Voice answer: transcribed in memory (never stored), then scored like a text answer."""
    await get_owned(db, InterviewSession, interview_id, user)
    data = await file.read(speech.MAX_AUDIO_BYTES + 1)
    try:
        speech.validate_audio(data)
    except speech.AudioError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    transcript = await speech.transcribe(data, file.filename or "answer.webm", user_id=user.id)
    if not transcript.strip():
        raise HTTPException(422, "We couldn't hear anything in that recording. Try again?")
    return await _answer(db, interview_id, user.id, transcript[:6000], skipped=False, mode="voice")


@router.post(
    "/{interview_id}/skip",
    dependencies=[Depends(limit_by_user("answer", "rate_limit_answer"))],
)
async def skip(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> AnswerOut:
    return await _answer(db, interview_id, user.id, "", skipped=True)


@router.post("/{interview_id}/hint")
async def hint(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> HintOut:
    try:
        return HintOut(hint=await interviewer.use_hint(db, interview_id, user.id))
    except InterviewError as exc:
        raise _http(exc) from None


@router.post("/{interview_id}/share")
async def share_report(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> ShareOut:
    """Create a read-only link to this finished report, valid for 7 days."""
    session = await get_owned(db, InterviewSession, interview_id, user)
    if session.report is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Finish the interview before sharing it")
    token, expires = create_share_token(session.id)
    return ShareOut(path=f"/r/{token}", expires_at=expires)


@router.post("/{interview_id}/finish")
async def finish(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> ReportOut:
    """Idempotent: calling it again returns the same report."""
    try:
        session = await interviewer.finish(db, interview_id, user.id)
    except InterviewError as exc:
        raise _http(exc) from None
    return ReportOut(session_id=session.id, **(session.report or {}))


@router.get("/{interview_id}/report")
async def get_report(interview_id: uuid.UUID, user: CurrentUser, db: DB) -> ReportOut:
    session = await get_owned(db, InterviewSession, interview_id, user)
    if session.report is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This interview isn't finished yet")
    return ReportOut(session_id=session.id, **session.report)
