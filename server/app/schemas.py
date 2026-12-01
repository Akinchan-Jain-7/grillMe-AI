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
