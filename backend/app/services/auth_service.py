import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException
import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import User


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _get_jwt_secret() -> bytes:
    settings = get_settings()
    if settings.SECRET_KEY.strip():
        return settings.SECRET_KEY.strip().encode("utf-8")
    secret_file = settings.storage_path / ".jwt_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if val:
            return val.encode("utf-8")
    generated = secrets.token_hex(32)
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    secret_file.write_text(generated, encoding="utf-8")
    return generated.encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    iterations = 260000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_s, salt, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_s)
        )
        return hmac.compare_digest(dk.hex(), digest_hex)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    settings = get_settings()
    now = int(time.time())
    exp = now + max(1, settings.JWT_EXPIRE_HOURS) * 3600
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {"sub": user.id, "email": user.email, "name": user.name, "iat": now, "exp": exp},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> Dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid token format")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
        raise ValueError("Invalid token signature")
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("Token expired")
    return payload


def get_current_user_optional(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user_id = str(payload.get("sub") or "")
        if not user_id:
            return None
        user = db.get(User, user_id)
        if user and user.is_active:
            return user
    except Exception:
        return None
    return None


def get_current_user(
    user: Optional[User] = Depends(get_current_user_optional),
) -> User:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def get_verified_user(
    user: User = Depends(get_current_user),
) -> User:
    settings = get_settings()
    if settings.REQUIRE_GOOGLE_VERIFICATION and not user.email_verified:
        raise HTTPException(
            status_code=403,
            detail="Strict Google verification is required. Please sign in with a verified Google account.",
        )
    return user


def verify_google_id_token(id_token: str) -> Dict[str, Any]:
    settings = get_settings()
    expected_aud = settings.GOOGLE_CLIENT_ID.strip()
    if not expected_aud:
        raise HTTPException(
            status_code=503,
            detail="Google Sign-In is not configured yet. Set GOOGLE_CLIENT_ID on the backend server.",
        )
    token = id_token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Missing Google ID token.")

    try:
        resp = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": token},
            timeout=15.0,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach Google verification service: {exc}") from exc

    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired Google credential.")

    info = resp.json()
    aud = str(info.get("aud") or "")
    iss = str(info.get("iss") or "")
    email = str(info.get("email") or "").strip().lower()
    email_verified = str(info.get("email_verified") or "").lower() == "true" or info.get("email_verified") is True
    sub = str(info.get("sub") or "").strip()

    if aud != expected_aud:
        raise HTTPException(status_code=401, detail="Google token audience mismatch.")
    if iss not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status_code=401, detail="Invalid Google token issuer.")
    if not email or not email_verified or not sub:
        raise HTTPException(status_code=403, detail="Your Google account email must be verified.")

    return {
        "sub": sub,
        "email": email,
        "name": str(info.get("name") or email.split("@")[0]).strip(),
        "email_verified": True,
    }
