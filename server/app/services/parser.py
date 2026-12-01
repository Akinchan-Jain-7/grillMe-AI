"""Resume / job description parsing: file -> text -> structured data.

1. Validate the upload by its magic bytes (never trust the file name or Content-Type).
2. Extract text with pypdf (PDF) or python-docx (DOCX).
3. Ask the LLM for structured output matching a Pydantic schema. The document is wrapped in
   <data> delimiters and the system prompt says to treat it strictly as data.
   `llm.chat_structured` validates the output and retries once on invalid JSON.

With `LLM_PROVIDER=fake`, a small keyword-based parser stands in for the LLM so tests and
local demos work offline and deterministically.
"""

import io
import re
import uuid
import zipfile
from typing import Literal

import docx
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import JobDescription, Resume
from app.services import llm
from app.services.matcher import KNOWN_SKILLS, normalise_all

MAX_TEXT_CHARS = 15_000  # what we send to the LLM; resumes are rarely longer
FileKind = Literal["pdf", "docx"]


class UploadError(Exception):
    """The file is not an acceptable resume. `status` is the HTTP status to return."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


# --- structured output schemas --------------------------------------------------------


class Project(BaseModel):
    name: str = Field(max_length=200)
    stack: list[str] = Field(default_factory=list, max_length=30)
    summary: str = Field(default="", max_length=1000)


class Experience(BaseModel):
    title: str = Field(max_length=200)
    company: str = Field(default="", max_length=200)
    summary: str = Field(default="", max_length=1000)


class ParsedResume(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=100)
    projects: list[Project] = Field(default_factory=list, max_length=20)
    experience: list[Experience] = Field(default_factory=list, max_length=20)
    education: list[str] = Field(default_factory=list, max_length=10)


class ParsedJD(BaseModel):
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)
    required_skills: list[str] = Field(default_factory=list, max_length=60)
    nice_to_have_skills: list[str] = Field(default_factory=list, max_length=60)


# --- file validation and text extraction -----------------------------------------------


def detect_kind(data: bytes) -> FileKind:
    """PDF files start with `%PDF-`. DOCX files are ZIP archives (`PK\\x03\\x04`) that
    contain `word/document.xml`."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
    raise UploadError("Please upload a PDF or DOCX resume.", status=415)


def extract_text(data: bytes) -> str:
    max_bytes = get_settings().max_resume_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise UploadError(
            f"Resume is too large (max {get_settings().max_resume_mb} MB).", status=413
        )
    kind = detect_kind(data)
    try:
        if kind == "pdf":
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            document = docx.Document(io.BytesIO(data))
            text = "\n".join(p.text for p in document.paragraphs)
    except (PdfReadError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        raise UploadError("We couldn't read that file. Is it a valid PDF or DOCX?") from exc
    text = re.sub(r"[ \t]+", " ", text).strip()
    if len(text) < 50:
        raise UploadError(
            "We couldn't find any text in that file. Scanned (image-only) PDFs aren't supported."
        )
    return text


# --- LLM prompts -------------------------------------------------------------------------

_RESUME_PROMPT = (
    "You extract structured data from a resume for an interview-practice app. "
    "Return skills (technologies, languages, tools, CS concepts), projects (name, tech stack, "
    "one-sentence summary), experience (title, company, summary) and education. "
    "Use only facts present in the resume; never invent anything. " + llm.SAFETY_RULES
)
_JD_PROMPT = (
    "You extract structured data from a job description for an interview-practice app. "
    "Return the job title, company, required skills and nice-to-have skills as short "
    "technology or concept names. Use only facts present in the text. " + llm.SAFETY_RULES
)


async def parse_resume(text: str, user_id: uuid.UUID | None = None) -> ParsedResume:
    messages: list[llm.Message] = [
        {"role": "system", "content": _RESUME_PROMPT},
        {"role": "user", "content": llm.wrap_data("resume", text[:MAX_TEXT_CHARS])},
    ]
    parsed = await llm.chat_structured(
        ParsedResume, messages, feature="parse_resume", user_id=user_id
    )
    parsed.skills = normalise_all(parsed.skills)
    return parsed


async def parse_jd(text: str, user_id: uuid.UUID | None = None) -> ParsedJD:
    messages: list[llm.Message] = [
        {"role": "system", "content": _JD_PROMPT},
        {"role": "user", "content": llm.wrap_data("job_description", text[:MAX_TEXT_CHARS])},
    ]
    parsed = await llm.chat_structured(ParsedJD, messages, feature="parse_jd", user_id=user_id)
    parsed.required_skills = normalise_all(parsed.required_skills)
    parsed.nice_to_have_skills = [
        s for s in normalise_all(parsed.nice_to_have_skills) if s not in parsed.required_skills
    ]
    return parsed


# --- persistence -------------------------------------------------------------------------


async def create_resume(
    db: AsyncSession, user_id: uuid.UUID, file_name: str, data: bytes
) -> Resume:
    text = extract_text(data)
    parsed = await parse_resume(text, user_id)
    resume = Resume(
        user_id=user_id,
        file_name=file_name[:255] or "resume",
        raw_text=text,
        parsed=parsed.model_dump(),
    )
    db.add(resume)
    await db.commit()
    await db.refresh(resume)
    return resume


async def create_job(
    db: AsyncSession, user_id: uuid.UUID, text: str, title: str | None, company: str | None
) -> JobDescription:
    parsed = await parse_jd(text, user_id)
    job = JobDescription(
        user_id=user_id,
        title=(title or parsed.title or "Untitled role")[:200],
        company=(company or parsed.company or None),
        raw_text=text,
        parsed=parsed.model_dump(),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


# --- deterministic fake parser (LLM_PROVIDER=fake) ------------------------------------------


def _data_block(messages: list[llm.Message]) -> str:
    match = re.search(r"<data[^>]*>\n(.*)\n</data>", messages[-1]["content"], flags=re.DOTALL)
    return match.group(1) if match else ""


def _find_skills(text: str) -> list[str]:
    lowered = f" {text.lower()} "
    found = []
    for skill in KNOWN_SKILLS:
        if re.search(rf"(?<![a-z0-9]){re.escape(skill)}(?![a-z0-9])", lowered):
            found.append(skill)
    for alias in ("k8s", "postgres", "js", "ml", "dsa", "rest apis"):
        if re.search(rf"(?<![a-z0-9]){alias}(?![a-z0-9])", lowered):
            found.append(alias)
    return normalise_all(found)


def _section(text: str, name: str) -> list[str]:
    """Bullet lines under a heading such as "Projects" until the next heading-like line."""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if re.fullmatch(rf"{name}:?", stripped, flags=re.IGNORECASE):
            inside = True
            continue
        if inside and stripped and not stripped.startswith(("-", "*", "•")) and stripped.istitle():
            break
        if inside and stripped.startswith(("-", "*", "•")):
            out.append(stripped.lstrip("-*• ").strip())
    return out


def _fake_resume(messages: list[llm.Message]) -> dict[str, object]:
    text = _data_block(messages)
    projects = []
    for line in _section(text, "projects")[:5]:
        name, _, summary = line.partition(":")
        projects.append(
            {
                "name": name.strip()[:200],
                "stack": _find_skills(line),
                "summary": summary.strip()[:1000],
            }
        )
    return {
        "skills": _find_skills(text),
        "projects": projects,
        "experience": [{"title": e[:200]} for e in _section(text, "experience")[:5]],
        "education": [e[:200] for e in _section(text, "education")[:3]],
    }


def _fake_jd(messages: list[llm.Message]) -> dict[str, object]:
    text = _data_block(messages)
    lowered = text.lower()
    split = re.search(r"nice to have|good to have|preferred|bonus", lowered)
    required_part = text[: split.start()] if split else text
    nice_part = text[split.start() :] if split else ""
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return {
        "title": first_line[:200],
        "required_skills": _find_skills(required_part),
        "nice_to_have_skills": _find_skills(nice_part),
    }


llm.fake_responders["parse_resume"] = _fake_resume
llm.fake_responders["parse_jd"] = _fake_jd
