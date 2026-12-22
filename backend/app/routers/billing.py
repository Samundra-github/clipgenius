import json
import uuid
from typing import Any, Dict

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import CreditPurchase, User
from app.services.auth_service import get_current_user
from app.services.billing_service import (
    CREDIT_PACKS,
    DAILY_FREE_ANALYSIS_LIMIT,
    LIFETIME_FREE_EXPORT_LIMIT,
    fulfill_purchase,
    get_usage_status,
    verify_stripe_webhook_signature,
)

router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    pack_id: str


class VerifySessionRequest(BaseModel):
    session_id: str


@router.get("/plans")
def get_plans() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "daily_free": {
            "id": "free",
            "name": "Free",
            "price_usd": 0.0,
            "daily_analysis_limit": DAILY_FREE_ANALYSIS_LIMIT,
            "free_exports_limit": LIFETIME_FREE_EXPORT_LIMIT,
            "description": "1 free AI analysis every day + 1 free clip export total",
        },
        "packs": list(CREDIT_PACKS.values()),
        "stripe_configured": bool(settings.STRIPE_SECRET_KEY.strip()),
    }


@router.get("/status")
def get_billing_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    status = get_usage_status(user)
    purchases = (
        db.query(CreditPurchase)
        .filter(CreditPurchase.user_id == user.id)
        .order_by(CreditPurchase.created_at.desc())
        .limit(10)
        .all()
    )
    status["purchases"] = [
        {
            "id": p.id,
            "pack_id": p.pack_id,
            "credits": p.credits,
            "amount_cents": p.amount_cents,
            "status": p.status,
            "created_at": p.created_at,
        }
        for p in purchases
    ]
    return status


@router.post("/checkout")
def create_checkout(
    req: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    pack = CREDIT_PACKS.get(req.pack_id)
    if not pack:
        raise HTTPException(status_code=400, detail="Invalid credit pack selected.")

    settings = get_settings()
    stripe_key = settings.STRIPE_SECRET_KEY.strip()
    if not stripe_key:
        raise HTTPException(
            status_code=503,
            detail="Stripe is not configured yet. Set STRIPE_SECRET_KEY on the backend server.",
        )

    frontend_base = settings.FRONTEND_URL.strip().rstrip("/") or "https://clipforgenius.netlify.app"
    success_url = f"{frontend_base}/pricing?status=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{frontend_base}/pricing?status=cancelled"

    form_data = {
        "mode": "payment",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "customer_email": user.email,
        "client_reference_id": user.id,
        "metadata[user_id]": user.id,
        "metadata[pack_id]": pack["id"],
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][unit_amount]": str(pack["amount_cents"]),
        "line_items[0][price_data][product_data][name]": f"ClipGenius AI — {pack['name']} ({pack['credits']} uses)",
        "line_items[0][price_data][product_data][description]": pack["description"],
    }

    resp = httpx.post(
        "https://api.stripe.com/v1/checkout/sessions",
        data=form_data,
        headers={"Authorization": f"Bearer {stripe_key}"},
        timeout=20.0,
    )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"Stripe checkout error: {resp.text}",
        )
    data = resp.json()
    session_id = data.get("id") or f"cs_{uuid.uuid4().hex}"
    checkout_url = data.get("url")
    if not checkout_url:
        raise HTTPException(status_code=502, detail="Stripe did not return a checkout URL.")

    purchase = CreditPurchase(
        user_id=user.id,
        pack_id=pack["id"],
        credits=pack["credits"],
        amount_cents=pack["amount_cents"],
        currency="usd",
        stripe_session_id=session_id,
        status="pending",
    )
    db.add(purchase)
    db.commit()

    return {"checkout_url": checkout_url, "session_id": session_id}


@router.post("/verify-session")
def verify_session(
    req: VerifySessionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    settings = get_settings()
    stripe_key = settings.STRIPE_SECRET_KEY.strip()
    if not stripe_key:
        raise HTTPException(status_code=503, detail="Stripe is not configured.")

    resp = httpx.get(
        f"https://api.stripe.com/v1/checkout/sessions/{req.session_id}",
        headers={"Authorization": f"Bearer {stripe_key}"},
        timeout=20.0,
    )
    if resp.status_code >= 400:
        raise HTTPException(status_code=400, detail="Could not verify Stripe session.")
    data = resp.json()
    if data.get("payment_status") == "paid":
        fulfill_purchase(db, req.session_id)
        db.refresh(user)
    return get_usage_status(user)


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    settings = get_settings()
    wh_secret = settings.STRIPE_WEBHOOK_SECRET.strip()
    if wh_secret and not verify_stripe_webhook_signature(payload, sig_header, wh_secret):
        raise HTTPException(status_code=400, detail="Invalid Stripe signature.")

    event = json.loads(payload.decode("utf-8"))
    if event.get("type") == "checkout.session.completed":
        session_obj = (event.get("data") or {}).get("object") or {}
        session_id = session_obj.get("id")
        if session_id and session_obj.get("payment_status") == "paid":
            fulfill_purchase(db, str(session_id))
    return {"received": True}
