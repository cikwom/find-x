import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import get_db, get_current_user
from app.email_service import email_is_configured, send_email
from app.limiter import limiter
from app.models.email_action_token import EmailActionToken
from app.models.user import User
from app.schemas import (
    EmailAddressRequest, PasswordResetRequest, TokenRead, UserCreate,
    UserProfileUpdate, UserRead, VerifyEmailRequest,
)
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])
VERIFY_TTL = timedelta(hours=24)
RESET_TTL = timedelta(minutes=30)


def _issue_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    raw_token = secrets.token_urlsafe(32)
    db.execute(
        update(EmailActionToken)
        .where(
            EmailActionToken.user_id == user.id,
            EmailActionToken.purpose == purpose,
            EmailActionToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    db.add(EmailActionToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        purpose=purpose,
        expires_at=datetime.now(timezone.utc) + ttl,
    ))
    return raw_token


def _send_action_email(user: User, raw_token: str, purpose: str) -> None:
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    if purpose == "verify_email":
        link = f"{frontend_url}/?verify_email={raw_token}"
        subject = "Verify your Find-X email"
        body = f"Hello {user.display_name},\n\nVerify your email address by opening this link (valid for 24 hours):\n{link}\n\nIf you did not create this account, you can ignore this email."
    else:
        link = f"{frontend_url}/?reset_password={raw_token}"
        subject = "Reset your Find-X password"
        body = f"Hello {user.display_name},\n\nReset your Find-X password using this one-time link (valid for 30 minutes):\n{link}\n\nIf you did not request this, you can ignore this email."
    send_email(user.email, subject, body)


def _consume_token(db: Session, raw_token: str, purpose: str) -> tuple[EmailActionToken, User]:
    digest = hashlib.sha256(raw_token.encode()).hexdigest()
    token = db.scalar(select(EmailActionToken).where(
        EmailActionToken.token_hash == digest,
        EmailActionToken.purpose == purpose,
        EmailActionToken.used_at.is_(None),
    ))
    now = datetime.now(timezone.utc)
    if token is None:
        raise HTTPException(status_code=400, detail="This link is invalid or has already been used.")
    expires_at = token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        token.used_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="This link has expired. Request a new one.")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="This link is invalid or has already been used.")
    return token, user


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/hour")
def register(request: Request, response: Response, payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    require_verification = os.getenv("REQUIRE_EMAIL_VERIFICATION", "false").lower() in {"1", "true", "yes"}
    if require_verification and not email_is_configured():
        raise HTTPException(status_code=503, detail="Email delivery is not configured. Please try again later.")

    user = User(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        email_verified=not require_verification,
    )
    db.add(user)
    db.flush()
    if require_verification:
        raw_token = _issue_token(db, user, "verify_email", VERIFY_TTL)
    db.commit()
    db.refresh(user)
    if require_verification:
        try:
            _send_action_email(user, raw_token, "verify_email")
        except Exception:
            db.delete(user)
            db.commit()
            raise HTTPException(status_code=503, detail="We could not send the verification email. Please try again.")
    return user


@router.post("/login", response_model=TokenRead)
@limiter.limit("5/minute")
def login(request: Request, response: Response, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.", headers={"WWW-Authenticate": "Bearer"})
    if os.getenv("REQUIRE_EMAIL_VERIFICATION", "false").lower() in {"1", "true", "yes"} and not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email before signing in.")
    return TokenRead(access_token=create_access_token(user.id))


@router.post("/verify-email")
@limiter.limit("10/hour")
def verify_email(request: Request, response: Response, payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    token, user = _consume_token(db, payload.token, "verify_email")
    token.used_at = datetime.now(timezone.utc)
    user.email_verified = True
    db.commit()
    return {"message": "Your email address has been verified. You can now sign in."}


@router.post("/resend-verification")
@limiter.limit("3/hour")
def resend_verification(request: Request, response: Response, payload: EmailAddressRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if user and user.is_active and not user.email_verified and email_is_configured():
        raw_token = _issue_token(db, user, "verify_email", VERIFY_TTL)
        db.commit()
        try:
            _send_action_email(user, raw_token, "verify_email")
        except Exception:
            pass
    return {"message": "If the account needs verification, a new link will be sent."}


@router.post("/forgot-password")
@limiter.limit("3/hour")
def forgot_password(request: Request, response: Response, payload: EmailAddressRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if user and user.is_active and email_is_configured():
        raw_token = _issue_token(db, user, "reset_password", RESET_TTL)
        db.commit()
        try:
            _send_action_email(user, raw_token, "reset_password")
        except Exception:
            # Do not reveal account existence or mail delivery failures.
            pass
    return {"message": "If an account exists for that email, a password reset link will be sent."}


@router.post("/reset-password")
@limiter.limit("5/hour")
def reset_password(request: Request, response: Response, payload: PasswordResetRequest, db: Session = Depends(get_db)):
    token, user = _consume_token(db, payload.token, "reset_password")
    user.password_hash = hash_password(payload.new_password)
    token.used_at = datetime.now(timezone.utc)
    db.execute(
        update(EmailActionToken)
        .where(
            EmailActionToken.user_id == user.id,
            EmailActionToken.purpose == "reset_password",
            EmailActionToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    db.commit()
    return {"message": "Your password has been reset. Please sign in with your new password."}


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserRead)
def update_profile(payload: UserProfileUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if not payload.model_fields_set:
        raise HTTPException(status_code=422, detail="Provide at least one profile setting to update.")
    if payload.display_name is not None:
        current_user.display_name = payload.display_name
    if payload.in_app_notifications_enabled is not None:
        current_user.in_app_notifications_enabled = payload.in_app_notifications_enabled
    db.commit()
    db.refresh(current_user)
    return current_user
