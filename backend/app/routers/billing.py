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

router = APIRouter(prefix="/billing", tags=["billing"])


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
            db.commit()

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
