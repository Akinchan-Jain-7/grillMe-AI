"""All Pydantic request/response schemas. Requests reject unknown fields (422)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RequestModel(BaseModel):
    """Base for request bodies: unknown fields are an error, strings are trimmed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    """Standard paginated list response."""

    items: list[T]
    total: int
    limit: int
    offset: int


# --- auth ------------------------------------------------------------------------------

Password = Field(min_length=8, max_length=128)


class RegisterIn(RequestModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Password

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class LoginIn(RequestModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class RefreshIn(RequestModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


class ForgotPasswordIn(RequestModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ResetPasswordIn(RequestModel):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Password


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class MessageOut(BaseModel):
    detail: str


# --- users -----------------------------------------------------------------------------


class UserOut(ResponseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_demo: bool
    created_at: datetime


class UserUpdateIn(RequestModel):
    full_name: str = Field(min_length=1, max_length=120)


class ChangePasswordIn(RequestModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Password


class ExportOut(BaseModel):
    """Everything we store about a user, as plain JSON."""

    exported_at: datetime
    user: UserOut
    data: dict[str, list[dict[str, Any]]]


# --- system ----------------------------------------------------------------------------


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str


class ReadyOut(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, str]


# --- resumes, jobs, matches --------------------------------------------------------------


class ResumeOut(ResponseModel):
    id: uuid.UUID
    file_name: str
    parsed: dict[str, Any]
    created_at: datetime


class ResumeDetail(ResumeOut):
    raw_text: str


class JobIn(RequestModel):
    text: str = Field(min_length=50, max_length=15_000)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)


class JobOut(ResponseModel):
    id: uuid.UUID
    title: str
    company: str | None
    parsed: dict[str, Any]
    created_at: datetime


class JobDetail(JobOut):
    raw_text: str


class MatchIn(RequestModel):
    resume_id: uuid.UUID
    jd_id: uuid.UUID


class MatchOut(BaseModel):
    id: uuid.UUID
    resume_id: uuid.UUID
    jd_id: uuid.UUID
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    summary: str
    created_at: datetime


# --- interviews --------------------------------------------------------------------------

SessionType = Literal["technical", "hr", "mixed", "deep_dive"]
Difficulty = Literal["easy", "medium", "hard"]


class InterviewCreate(RequestModel):
    """Either a `preset` key, or type/role/difficulty/num_questions (defaults filled in)."""

    preset: str | None = Field(default=None, max_length=40)
    type: SessionType | None = None
    role: str | None = Field(default=None, min_length=2, max_length=120)
    difficulty: Difficulty | None = None
    num_questions: int | None = Field(default=None, ge=1, le=20)
    resume_id: uuid.UUID | None = None
    jd_id: uuid.UUID | None = None
    live: bool = False  # spoken interview: quick reactions, answers scored at the end


class PresetOut(BaseModel):
    key: str
    name: str
    description: str
    type: SessionType
    role: str
    num_questions: int
    mix: dict[str, int]
    topics: list[str]


class Progress(BaseModel):
    phase: str
    question_number: int
    total_questions: int
    is_followup: bool
    live: bool


class InterviewOut(ResponseModel):
    id: uuid.UUID
    type: str
    role: str
    difficulty: str
    num_questions: int
    status: str
    overall_score: float | None
    resume_id: uuid.UUID | None
    jd_id: uuid.UUID | None
    created_at: datetime
    finished_at: datetime | None


class TurnOut(ResponseModel):
    id: uuid.UUID
    index: int
    question: str
    is_followup: bool
    answer_text: str | None
    answer_mode: str
    used_hint: bool
    skipped: bool
    scores: dict[str, Any] | None
    feedback: str | None
    ideal_answer: str | None


class InterviewDetail(InterviewOut):
    progress: Progress
    turns: list[TurnOut]


class AnswerIn(RequestModel):
    text: str = Field(min_length=1, max_length=6000)


class EvaluationOut(BaseModel):
    overall: float
    scores: dict[str, int]
    feedback: list[str]
    ideal_answer: str
    citations: list[str]


class AnswerOut(BaseModel):
    turn_id: uuid.UUID
    evaluation: EvaluationOut | None  # None in live interviews: scored when they finish
    status: str
    progress: Progress
    transcript: str | None = None  # set for voice answers


class HintOut(BaseModel):
    hint: str


class ReportOut(BaseModel):
    session_id: uuid.UUID
    overall_score: float
    answered: int
    skipped: int
    per_question: list[dict[str, Any]]
    per_topic: dict[str, float]
    strengths: list[str]
    weak_topics: list[str]
    next_steps: list[str]


# --- practice, dashboard, admin ------------------------------------------------------------


class PracticeAttemptOut(BaseModel):
    overall: float
    scores: dict[str, int]
    feedback: list[str]
    ideal_answer: str
    citations: list[str]


class PracticeItem(BaseModel):
    question_id: uuid.UUID
    topic: str
    difficulty: str
    text: str
    attempt: PracticeAttemptOut | None


class PracticeToday(BaseModel):
    date: str
    items: list[PracticeItem]


class PracticeAnswerIn(RequestModel):
    text: str = Field(min_length=1, max_length=6000)


class TrendPoint(BaseModel):
    session_id: uuid.UUID
    date: datetime
    score: float
    type: str


class MasteryOut(BaseModel):
    topic: str
    score: float
    attempts: int
    due_at: datetime


class DashboardOut(BaseModel):
    score_trend: list[TrendPoint]
    mastery: list[MasteryOut]
    sessions_this_week: int
    streak_days: int
    recent: list[InterviewOut]


class UsageDay(BaseModel):
    date: str
    calls: int
    tokens: int
    cost_usd: float
    cache_hit_rate: float


class UsageFeature(BaseModel):
    feature: str
    calls: int
    tokens: int
    cost_usd: float
    avg_latency_ms: int


class UsageOut(BaseModel):
    days: int
    total_calls: int
    total_tokens: int
    total_cost_usd: float
    cache_hit_rate: float
    users: int
    per_day: list[UsageDay]
    per_feature: list[UsageFeature]


class IngestOut(BaseModel):
    kb_version: int
    chunks_total: int
    chunks_embedded: int
    chunks_deleted: int
    questions_total: int
    questions_embedded: int
    questions_deleted: int


class ShareOut(BaseModel):
    path: str  # append to the web app's origin, e.g. https://app.example/r/<token>
    expires_at: datetime


class SharedReportOut(BaseModel):
    role: str
    type: str
    finished_at: datetime | None
    report: ReportOut
