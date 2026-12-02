"""Application settings, loaded from environment variables (and `.env` in dev).

Every variable is documented in the repo-root `.env.example`.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-production-use-a-long-random-value"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["dev", "test", "prod"] = "dev"
    public_app_url: str = "http://127.0.0.1:5173"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    max_request_bytes: int = 11_000_000

    database_url: str = "postgresql+psycopg://grillme:grillme@127.0.0.1:5433/grillme"
    redis_url: str = ""

    jwt_secret: str = DEFAULT_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30

    llm_provider: Literal["openai", "fake"] = "fake"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-5-mini"
    openai_eval_model: str = "gpt-5-mini"
    openai_embed_model: str = "text-embedding-3-small"
    openai_stt_model: str = "gpt-transcribe"
    openai_voice_model: str = "gpt-realtime-2.1-mini"
    openai_voice: str = "marin"
    embed_dimensions: int = 1536
    # Low temperature makes scoring more consistent. Leave unset for models that only accept
    # their default temperature (e.g. reasoning models).
    eval_temperature: float | None = None
    # minimal | low | medium | high for reasoning models; empty for models without reasoning.
    openai_reasoning_effort: str = "low"
    openai_live_reasoning_effort: str = "minimal"  # quick reactions in live interviews
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 3
    price_chat_input_per_1k: float = 0.00025
    price_chat_output_per_1k: float = 0.002
    price_eval_input_per_1k: float = 0.00025
    price_eval_output_per_1k: float = 0.002
    price_embed_input_per_1k: float = 0.00002
    price_voice_input_per_1k: float = 0.0006
    price_voice_output_per_1k: float = 0.02

    max_sessions_per_day: int = 5
    demo_max_sessions_per_day: int = 3
    max_resume_mb: int = 5
    max_audio_seconds: int = 120

    rate_limit_enabled: bool = True
    rate_limit_login_ip: str = "10/minute"
    rate_limit_login_email: str = "5/minute"
    rate_limit_register: str = "5/hour"
    rate_limit_answer: str = "30/minute"
    rate_limit_audio: str = "10/minute"
    rate_limit_speech: str = "20/minute"
    rate_limit_forgot_password: str = "3/hour"

    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "GrillMe AI <no-reply@grillme.local>"
    smtp_starttls: bool = False

    demo_password: str = Field(default="change-me-demo")
    admin_email: str = "admin@grillme-ai.dev"
    admin_password: str = ""  # seed_demo creates the admin only when this is set

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @model_validator(mode="after")
    def _refuse_unsafe_prod(self) -> "Settings":
        if self.app_env == "prod":
            if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be set to a strong value (32+ chars) in prod")
            if self.llm_provider == "openai" and not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
