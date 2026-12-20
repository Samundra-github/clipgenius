import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import CreditPurchase, User

DAILY_FREE_LIMIT = 1

CREDIT_PACKS: Dict[str, Dict[str, Any]] = {
    "pack_5": {
        "id": "pack_5",
        "name": "Starter Pack",
        "price_usd": 1.0,
        "amount_cents": 100,
        "credits": 5,
        "description": "5 clip exports — never expire",
    },
    "pack_15": {
        "id": "pack_15",
        "name": "Creator Pack",
        "price_usd": 5.0,
        "amount_cents": 500,
        "credits": 15,
        "description": "15 clip exports — never expire",
    },
}


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def get_usage_status(user: User) -> Dict[str, Any]:
    settings = get_settings()
    today = _today_utc()
    used_today = (
        int(user.daily_free_used_count or 0)
        if user.daily_free_used_date == today
        else 0
    )
    daily_free_remaining = max(0, DAILY_FREE_LIMIT - used_today)
    paid_credits = max(0, int(user.paid_credits or 0))
    return {
        "plan": user.plan or "free",
        "daily_free_limit": DAILY_FREE_LIMIT,
        "daily_free_remaining": daily_free_remaining,
        "paid_credits": paid_credits,
        "total_available": daily_free_remaining + paid_credits,
        "stripe_configured": bool(settings.STRIPE_SECRET_KEY.strip()),
    }


def consume_use(db: Session, user: User) -> str:
    today = _today_utc()
    used_today = (
        int(user.daily_free_used_count or 0)
        if user.daily_free_used_date == today
        else 0
    )
    if used_today < DAILY_FREE_LIMIT:
        user.daily_free_used_date = today
        user.daily_free_used_count = used_today + 1
        db.commit()
        db.refresh(user)
        return "daily_free"

    if int(user.paid_credits or 0) > 0:
        user.paid_credits = int(user.paid_credits or 0) - 1
        db.commit()
        db.refresh(user)
        return "paid_credit"

    raise HTTPException(
        status_code=402,
        detail=(
            "You've used your 1 free daily export and have 0 credits left. "
            "Buy 5 uses for $1 or 15 uses for $5 on the Pricing page."
        ),
    )


def fulfill_purchase(db: Session, stripe_session_id: str) -> Optional[CreditPurchase]:
    purchase = (
        db.query(CreditPurchase)
        .filter(CreditPurchase.stripe_session_id == stripe_session_id)
        .first()
    )
    if not purchase:
        return None
    if purchase.status == "completed":
        return purchase

    user = db.get(User, purchase.user_id)
    if user:
        user.paid_credits = int(user.paid_credits or 0) + int(purchase.credits)
        user.plan = "credits"

    purchase.status = "completed"
    purchase.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(purchase)
    return purchase


def verify_stripe_webhook_signature(
    payload: bytes, sig_header: str, secret: str
) -> bool:
    if not sig_header or not secret:
        return False
    timestamp = ""
    signatures = []
    for part in sig_header.split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k == "t":
            timestamp = v
        elif k == "v1":
            signatures.append(v)
    if not timestamp or not signatures:
        return False
    signed_payload = f"{timestamp}.".encode("utf-8") + payload
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in signatures)
