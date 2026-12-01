"""Password-reset email over SMTP (Mailpit locally: http://127.0.0.1:8025)."""

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def _reset_email(to: str, name: str, link: str) -> EmailMessage:
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = "Reset your GrillMe AI password"
    msg["From"] = settings.smtp_from
    msg["To"] = to
    minutes = settings.password_reset_minutes
    msg.set_content(
        f"Hi {name},\n\n"
        "Someone (hopefully you) asked to reset your GrillMe AI password.\n"
        f"Use this link within {minutes} minutes. It works once:\n\n{link}\n\n"
        "If you didn't ask for this, ignore this email; your password stays the same.\n\n"
        "GrillMe AI - the AI interviewer that grills you on your own resume."
    )
    return msg


def _send(msg: EmailMessage) -> None:
    s = get_settings()
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


async def send_password_reset(to: str, name: str, token: str) -> None:
    """Never raises: the forgot-password endpoint always answers 202 either way."""
    link = f"{get_settings().public_app_url}/reset?token={token}"
    try:
        await asyncio.to_thread(_send, _reset_email(to, name, link))
    except Exception:
        log.exception("failed to send password reset email")
