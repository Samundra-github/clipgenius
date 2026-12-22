from datetime import datetime
import secrets
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import User
from app.services.auth_service import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_google_id_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(..., min_length=10)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    email_verified: bool = False
    auth_provider: str = "google"
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.get("/config")
def auth_config():
    settings = get_settings()
    return {
        "google_client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "require_google_verification": bool(settings.REQUIRE_GOOGLE_VERIFICATION),
    }


@router.post("/google", response_model=AuthResponse)
def google_login(req: GoogleAuthRequest, db: Session = Depends(get_db)):
    g = verify_google_id_token(req.id_token)
    user = db.query(User).filter(User.google_sub == g["sub"]).first()
    if not user:
        user = db.query(User).filter(User.email == g["email"]).first()

    if user:
        user.google_sub = g["sub"]
        user.email_verified = True
        user.auth_provider = "google"
        if not user.name:
            user.name = g["name"]
    else:
        user = User(
            email=g["email"],
            name=g["name"],
            password_hash=hash_password(secrets.token_hex(24)),
            google_sub=g["sub"],
            email_verified=True,
            auth_provider="google",
            is_active=True,
        )
        db.add(user)

    db.commit()
    db.refresh(user)
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    return AuthResponse(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/register", response_model=AuthResponse)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.REQUIRE_GOOGLE_VERIFICATION:
        raise HTTPException(
            status_code=403,
            detail="Strict Google verification is enabled. Please sign in with your verified Google account.",
        )
    email = req.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        email=email,
        name=req.name.strip(),
        password_hash=hash_password(req.password),
        email_verified=False,
        auth_provider="password",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthResponse(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.REQUIRE_GOOGLE_VERIFICATION:
        raise HTTPException(
            status_code=403,
            detail="Strict Google verification is enabled. Please sign in with your verified Google account.",
        )
    email = req.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    return AuthResponse(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/logout")
def logout():
    return {"ok": True}
