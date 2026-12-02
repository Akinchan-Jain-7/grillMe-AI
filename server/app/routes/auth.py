"""Auth routes: register, login, refresh (single-use rotation), logout, password reset."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.config import get_settings
from app.deps import DB, enforce_rate_limit, limit_by_ip
from app.models import User
from app.schemas import (
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
)
from app.security import (
    AuthError,
    consume_password_reset,
    create_password_reset,
    hash_password,
    issue_token_pair,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from app.services import mail

router = APIRouter(prefix="/auth", tags=["auth"])

# One message for every login failure: never reveal whether the email exists.
_BAD_LOGIN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
_BAD_REFRESH = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
_BAD_RESET = "This reset link is invalid or has expired"


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip("register", "rate_limit_register"))],
)
async def register(body: RegisterIn, db: DB) -> TokenOut:
    if await db.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(
        email=body.email, full_name=body.full_name, password_hash=hash_password(body.password)
    )
    db.add(user)
    await db.flush()
    pair = await issue_token_pair(db, user.id)
    await db.commit()
    return TokenOut(access_token=pair.access_token, refresh_token=pair.refresh_token)


@router.post("/login", dependencies=[Depends(limit_by_ip("login", "rate_limit_login_ip"))])
async def login(body: LoginIn, db: DB) -> TokenOut:
    await enforce_rate_limit(get_settings().rate_limit_login_email, f"login:email:{body.email}")
    user = await db.scalar(select(User).where(User.email == body.email))
    # verify_password always runs a full argon2 check (dummy hash for unknown emails),
    # so response time doesn't reveal whether the account exists.
    ok = verify_password(user.password_hash if user else None, body.password)
    if user is None or not ok or not user.is_active:
        raise _BAD_LOGIN
    pair = await issue_token_pair(db, user.id)
    await db.commit()
    return TokenOut(access_token=pair.access_token, refresh_token=pair.refresh_token)


@router.post("/demo", dependencies=[Depends(limit_by_ip("demo", "rate_limit_login_ip"))])
async def demo_login(db: DB) -> TokenOut:
    """ "Try demo": log into the shared, read-only demo account created by
    scripts/seed_demo.py. No password needed, so none is shipped in the web app."""
    user = await db.scalar(select(User).where(User.is_demo, User.is_active).limit(1))
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The demo isn't set up on this server")
    pair = await issue_token_pair(db, user.id)
    await db.commit()
    return TokenOut(access_token=pair.access_token, refresh_token=pair.refresh_token)


@router.post("/refresh")
async def refresh(body: RefreshIn, db: DB) -> TokenOut:
    try:
        _, pair = await rotate_refresh_token(db, body.refresh_token)
    except AuthError:
        await db.commit()  # keep the "revoke everything" done on reuse detection
        raise _BAD_REFRESH from None
    await db.commit()
    return TokenOut(access_token=pair.access_token, refresh_token=pair.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, db: DB) -> None:
    await revoke_refresh_token(db, body.refresh_token)
    await db.commit()


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(body: ForgotPasswordIn, db: DB) -> MessageOut:
    """Always 202 with the same message, whether or not the email exists."""
    await enforce_rate_limit(
        get_settings().rate_limit_forgot_password, f"forgot:email:{body.email}"
    )
    user = await db.scalar(select(User).where(User.email == body.email))
    if user is not None and user.is_active and not user.is_demo:
        token = await create_password_reset(db, user.id)
        await db.commit()
        await mail.send_password_reset(user.email, user.full_name, token)
    return MessageOut(detail="If that email has an account, a reset link is on its way.")


@router.post("/reset-password", status_code=status.HTTP_202_ACCEPTED)
async def reset_password(body: ResetPasswordIn, db: DB) -> MessageOut:
    try:
        user_id = await consume_password_reset(db, body.token)
    except AuthError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, _BAD_RESET) from None
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired"
        )
    user.password_hash = hash_password(body.new_password)
    await revoke_all_refresh_tokens(db, user.id)  # log out every device
    await db.commit()
    return MessageOut(detail="Password updated. Please log in again.")
