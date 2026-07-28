from datetime import datetime, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..deps import require_agency_admin, SessionContext
from ..billing_service import (
    create_checkout_session, create_billing_portal_session, construct_webhook_event,
    is_billing_configured, PLAN_SEAT_LIMITS,
)
from ..email_service import send_payment_notification_to_superadmins

router = APIRouter(prefix="/billing", tags=["billing"])

PLAN_DISPLAY_PRICES_CENTS = {"free": 0, "pro": 4900, "enterprise": 19900}


def _create_receipt(db: Session, *, agency_id: str, description: str, plan: str, amount_cents: int,
                     source: str, created_by_user_id: str | None = None) -> models.BillingReceipt:
    """
    Every event that changes what an agency pays gets a permanent,
    printable record - self-serve checkout, a platform-admin manual
    override, or a Stripe webhook confirming an actual charge. The
    receipt number is short and unique, not just the row's UUID, so it
    reads like a real invoice number on a printed page.
    """
    receipt_number = f"RCPT-{datetime.now(timezone.utc).strftime('%Y%m')}-{secrets.token_hex(4).upper()}"
    receipt = models.BillingReceipt(
        agency_id=agency_id, receipt_number=receipt_number, description=description, plan=plan,
        amount_cents=amount_cents, source=source, created_by_user_id=created_by_user_id,
    )
    db.add(receipt)
    return receipt


class CheckoutRequest(BaseModel):
    plan: str  # pro | enterprise


@router.get("/status")
def billing_status(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    seats_used = (
        db.query(func.count(models.AgencyMembership.id))
        .filter(models.AgencyMembership.agency_id == agency.id,
                models.AgencyMembership.status != models.MembershipStatus.removed)
        .scalar()
    )
    return {
        "plan": agency.plan, "seat_limit": agency.seat_limit, "seats_used": seats_used,
        "subscription_status": agency.subscription_status, "billing_configured": is_billing_configured(),
    }


@router.post("/checkout")
def start_checkout(body: CheckoutRequest, session: SessionContext = Depends(require_agency_admin),
                    db: Session = Depends(get_db)):
    if body.plan not in ("pro", "enterprise"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "plan must be 'pro' or 'enterprise'")
    agency = db.query(models.Agency).get(session.agency_id)
    user = db.query(models.User).get(session.user_id)

    result = create_checkout_session(
        agency_id=agency.id, agency_name=agency.name, plan=body.plan, customer_email=user.email,
        existing_stripe_customer_id=agency.stripe_customer_id,
    )
    if not result.get("configured"):
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED,
                             result.get("error") or "Billing isn't configured on this deployment yet")
    return {"checkout_url": result["checkout_url"]}


@router.post("/portal")
def open_billing_portal(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    agency = db.query(models.Agency).get(session.agency_id)
    if not agency.stripe_customer_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No billing account yet - start a checkout first")
    result = create_billing_portal_session(stripe_customer_id=agency.stripe_customer_id)
    if not result.get("configured"):
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Billing isn't configured on this deployment yet")
    return {"portal_url": result["portal_url"]}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    event = construct_webhook_event(payload, sig_header)
    if not event:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid webhook signature or billing not configured")

    data = event["data"]["object"]
    event_type = event["type"]

    if event_type == "checkout.session.completed":
        agency_id = data.get("client_reference_id") or data.get("metadata", {}).get("agency_id")
        plan = data.get("metadata", {}).get("plan", "pro")
        agency = db.query(models.Agency).get(agency_id) if agency_id else None
        if agency:
            agency.plan = plan
            agency.seat_limit = PLAN_SEAT_LIMITS.get(plan, agency.seat_limit)
            agency.stripe_customer_id = data.get("customer")
            agency.stripe_subscription_id = data.get("subscription")
            agency.subscription_status = "active"
            receipt = _create_receipt(db, agency_id=agency.id, description=f"Upgrade to {plan.title()}", plan=plan,
                                       amount_cents=data.get("amount_total") or PLAN_DISPLAY_PRICES_CENTS.get(plan, 0),
                                       source="webhook")
            db.commit()

            superadmin_emails = [
                r[0] for r in db.query(models.User.email).filter(models.User.is_superadmin.is_(True)).all()
            ]
            if superadmin_emails:
                send_payment_notification_to_superadmins(
                    to_emails=superadmin_emails, agency_name=agency.name, plan=plan,
                    amount_cents=receipt.amount_cents, receipt_number=receipt.receipt_number,
                )

    elif event_type in ("customer.subscription.updated", "customer.subscription.deleted"):
        sub_id = data.get("id")
        agency = db.query(models.Agency).filter(models.Agency.stripe_subscription_id == sub_id).first()
        if agency:
            if event_type == "customer.subscription.deleted":
                agency.plan = "free"
                agency.seat_limit = PLAN_SEAT_LIMITS["free"]
                agency.subscription_status = "canceled"
            else:
                agency.subscription_status = data.get("status")
            db.commit()

    return {"received": True}


@router.get("/receipts")
def list_receipts(session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(models.BillingReceipt)
        .filter(models.BillingReceipt.agency_id == session.agency_id)
        .order_by(models.BillingReceipt.created_at.desc())
        .all()
    )
    return [
        {"id": r.id, "receipt_number": r.receipt_number, "description": r.description, "plan": r.plan,
         "amount_cents": r.amount_cents, "currency": r.currency, "source": r.source,
         "created_at": r.created_at.isoformat()}
        for r in rows
    ]


@router.get("/receipts/{receipt_id}")
def get_receipt(receipt_id: str, session: SessionContext = Depends(require_agency_admin), db: Session = Depends(get_db)):
    """Full detail for one receipt, including the agency's own name/details
    - everything a printable receipt page needs in a single call."""
    receipt = (
        db.query(models.BillingReceipt)
        .filter(models.BillingReceipt.id == receipt_id, models.BillingReceipt.agency_id == session.agency_id)
        .first()
    )
    if not receipt:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Receipt not found")
    agency = db.query(models.Agency).get(session.agency_id)
    created_by = db.query(models.User).get(receipt.created_by_user_id) if receipt.created_by_user_id else None
    return {
        "id": receipt.id, "receipt_number": receipt.receipt_number, "description": receipt.description,
        "plan": receipt.plan, "amount_cents": receipt.amount_cents, "currency": receipt.currency,
        "source": receipt.source, "created_at": receipt.created_at.isoformat(),
        "created_by_name": created_by.name if created_by else None,
        "agency_name": agency.name, "agency_industry": agency.industry, "agency_website": agency.website,
    }
