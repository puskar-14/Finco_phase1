import hashlib
import hmac
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

import jwt
import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import User, get_db

SECRET_KEY = os.environ.get("FINAI_SECRET_KEY", "finai-dev-secret-key-change-in-prod-94821")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 168

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a password against the stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt, expected = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 120_000
        ).hex()
        return hmac.compare_digest(actual, expected)
    except ValueError:
        return False


def generate_recovery_code() -> str:
    """Generate a readable 12-hex-character account recovery key."""
    raw = secrets.token_hex(6).upper()
    return f"FINCO-{raw[:4]}-{raw[4:8]}-{raw[8:12]}"


def generate_otp_code() -> str:
    """Generate a 6-digit one-time verification code."""
    return f"{secrets.randbelow(900000) + 100000:06d}"


def send_email_otp(recipient_email: str, code: str, purpose_label: str) -> dict:
    """Send a 6-digit one-time verification code via Mailjet HTTPS API or SMTP."""
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user
    smtp_port = int(os.environ.get("SMTP_PORT", "587") or 587)

    if not smtp_host or not smtp_user or not smtp_pass:
        raise HTTPException(
            status_code=503,
            detail="Email delivery is not configured on the server yet. Please configure SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in backend/.env.",
        )

    subject = f"Finco Verification Code: {code}"
    body_text = (
        f"Your Finco one-time code for {purpose_label} is: {code}\n\n"
        "This code expires in 10 minutes. If you did not request this, you can safely ignore this email."
    )

    # Use Mailjet HTTPS Send API (port 443) so Render Free Tier / Cloud Run can send without port 587 blocks
    if smtp_host.lower().endswith("mailjet.com") and os.environ.get("SMTP_TRANSPORT", "").lower() != "smtp":
        mj_payload = {
            "Messages": [
                {
                    "From": {"Email": smtp_from, "Name": "Finco Security"},
                    "To": [{"Email": recipient_email}],
                    "Subject": subject,
                    "TextPart": body_text,
                }
            ]
        }
        try:
            with httpx.Client(auth=(smtp_user, smtp_pass), timeout=15.0) as client:
                resp = client.post("https://api.mailjet.com/v3.1/send", json=mj_payload)
            if resp.status_code >= 400:
                err_detail = f"Mailjet returned HTTP {resp.status_code}"
                try:
                    err_json = resp.json()
                    msg_err = err_json.get("ErrorMessage") or (
                        (err_json.get("Messages") or [{}])[0].get("Errors") or [{}]
                    )[0].get("ErrorMessage")
                    if msg_err:
                        err_detail = msg_err
                except Exception:
                    pass
                raise RuntimeError(err_detail)
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Could not send verification email: {exc}",
            )
        return {
            "delivery_mode": "email",
            "message": f"A 6-digit verification code has been sent to {recipient_email}.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Finco Security <{smtp_from}>"
    msg["To"] = recipient_email
    msg.set_content(body_text)
    try:
        if smtp_port == 465 and os.environ.get("SMTP_USE_SSL", "true").lower() != "false":
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=12) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=12) as server:
                if os.environ.get("SMTP_USE_TLS", "true").lower() != "false":
                    server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not send verification email: {exc}",
        )

    return {
        "delivery_mode": "email",
        "message": f"A 6-digit verification code has been sent to {recipient_email}.",
    }


def create_2fa_challenge_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "purpose": "2fa_login",
        "tv": int(getattr(user, "token_version", 1) or 1),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_2fa_challenge_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("purpose") != "2fa_login":
            raise ValueError("Invalid challenge purpose")
        return {
            "user_id": int(payload.get("sub", 0)),
            "tv": int(payload.get("tv", 1)),
        }
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="2FA verification session expired. Please sign in again.",
        )


def create_signup_challenge_token(
    email: str, full_name: str, password_hash: str, code_hash: str
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "signup_email_otp",
        "email": email,
        "full_name": full_name,
        "password_hash": password_hash,
        "code_hash": code_hash,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_signup_challenge_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("purpose") != "signup_email_otp":
            raise ValueError("Invalid signup challenge purpose")
        email = (payload.get("email") or "").strip().lower()
        full_name = (payload.get("full_name") or "").strip()
        password_hash = payload.get("password_hash") or ""
        code_hash = payload.get("code_hash") or ""
        if not email or not full_name or not password_hash or not code_hash:
            raise ValueError("Incomplete signup challenge")
        return {
            "email": email,
            "full_name": full_name,
            "password_hash": password_hash,
            "code_hash": code_hash,
        }
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email confirmation session expired. Please request a new verification code.",
        )


def verify_google_id_token(id_token: str, expected_client_id: str) -> dict:
    """Verify a Google Identity Services ID token via Google's tokeninfo endpoint."""
    try:
        res = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token},
            timeout=8.0,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach Google authentication service: {exc}",
        )
    if res.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired Google credential.")
    info = res.json()
    aud = str(info.get("aud") or "").strip()
    if aud != expected_client_id:
        raise HTTPException(status_code=401, detail="Google token client ID mismatch.")
    iss = str(info.get("iss") or "").strip()
    if iss not in ("https://accounts.google.com", "accounts.google.com"):
        raise HTTPException(status_code=401, detail="Untrusted Google token issuer.")
    email_verified = str(info.get("email_verified") or "").lower() == "true" or info.get("email_verified") is True
    email = str(info.get("email") or "").strip().lower()
    if not email or not email_verified:
        raise HTTPException(status_code=401, detail="Google account email must be verified.")
    return {
        "email": email,
        "full_name": str(info.get("name") or email.split("@")[0]).strip()[:120],
        "sub": str(info.get("sub") or ""),
    }


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "tv": int(getattr(user, "token_version", 1) or 1),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", 0))
        token_tv = int(payload.get("tv", 1))
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    user_tv = int(getattr(user, "token_version", 1) or 1)
    if token_tv != user_tv:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked. Please sign in again.",
        )
    return user


def is_admin_role(role: Optional[str]) -> bool:
    return (role or "").lower() in ("admin", "super_admin")


def is_super_admin_role(role: Optional[str]) -> bool:
    return (role or "").lower() == "super_admin"


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not is_admin_role(current_user.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


def require_super_admin(current_user: User = Depends(get_current_user)) -> User:
    if not is_super_admin_role(current_user.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin privileges required",
        )
    return current_user


def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if credentials is None or not credentials.credentials:
        return None
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", 0))
        token_tv = int(payload.get("tv", 1))
    except (jwt.PyJWTError, ValueError):
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        return None
    user_tv = int(getattr(user, "token_version", 1) or 1)
    if token_tv != user_tv:
        return None
    return user
