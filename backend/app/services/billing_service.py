import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import CreditPurchase, User

DAILY_FREE_ANALYSIS_LIMIT = 1
LIFETIME_FREE_EXPORT_LIMIT = 1

CREDIT_PACKS: Dict[str, Dict[str, Any]] = {
    "basic": {
        "id": "basic",
        "name": "Basic",
        "price_usd": 3.0,
        "amount_cents": 300,
        "credits": 10,
        "description": "10 clip exports + unlimited daily AI analysis",
    },
    "premium": {
        "id": "premium",
        "name": "Premium",
        "price_usd": 7.0,
        "amount_cents": 700,
        "credits": 30,
        "description": "30 clip exports + unlimited daily AI analysis",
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
    paid_credits = max(0, int(user.paid_credits or 0))
    daily_analysis_remaining = (
        999 if paid_credits > 0 else max(0, DAILY_FREE_ANALYSIS_LIMIT - used_today)
    )
    free_exports_used = max(0, int(user.free_exports_used or 0))
    free_exports_remaining = max(0, LIFETIME_FREE_EXPORT_LIMIT - free_exports_used)
    return {
        "plan": user.plan or "free",
        "daily_analysis_limit": DAILY_FREE_ANALYSIS_LIMIT,
        "daily_analysis_remaining": daily_analysis_remaining,
        "free_exports_limit": LIFETIME_FREE_EXPORT_LIMIT,
        "free_exports_remaining": free_exports_remaining,
        "paid_credits": paid_credits,
        "total_exports_available": free_exports_remaining + paid_credits,
        "stripe_configured": bool(settings.STRIPE_SECRET_KEY.strip()),
    }


def consume_daily_analysis(db: Session, user: User) -> str:
    if int(user.paid_credits or 0) > 0:
        return "paid_unlimited"
    today = _today_utc()
    used_today = (
        int(user.daily_free_used_count or 0)
        if user.daily_free_used_date == today
        else 0
    )
    if used_today < DAILY_FREE_ANALYSIS_LIMIT:
        user.daily_free_used_date = today
        user.daily_free_used_count = used_today + 1
        db.commit()
        db.refresh(user)
        return "daily_free"

    raise HTTPException(
        status_code=402,
        detail=(
            "You've used your 1 free AI analysis for today. "
            "Upgrade to Basic ($3) or Premium ($7) for unlimited daily analysis and more exports."
        ),
    )


def consume_export(db: Session, user: User) -> str:
    used_free = max(0, int(user.free_exports_used or 0))
    if used_free < LIFETIME_FREE_EXPORT_LIMIT:
        user.free_exports_used = used_free + 1
        db.commit()
        db.refresh(user)
        return "lifetime_free_export"

    if int(user.paid_credits or 0) > 0:
        user.paid_credits = int(user.paid_credits or 0) - 1
        db.commit()
        db.refresh(user)
        return "paid_credit"

    raise HTTPException(
        status_code=402,
        detail=(
            "You've used your 1 free export. "
            "Upgrade to Basic ($3 for 10 exports) or Premium ($7 for 30 exports) on the Pricing page."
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
        user.plan = purchase.pack_id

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
