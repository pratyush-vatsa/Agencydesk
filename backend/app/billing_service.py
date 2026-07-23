"""
Billing via Stripe Checkout + webhooks.

Same philosophy as email_service.py: works with zero configuration (billing
endpoints report "not configured" rather than crashing), and does the real
thing the moment STRIPE_SECRET_KEY is set. Nothing about the rest of the
app depends on Stripe actually being configured - an agency's plan/seat
limit still lives on the Agency row regardless of how it got set.
"""
import os

try:
    import stripe
except ImportError:
    stripe = None

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET")
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5173")

PLAN_PRICE_IDS = {
    "pro": os.environ.get("STRIPE_PRICE_PRO", ""),
    "enterprise": os.environ.get("STRIPE_PRICE_ENTERPRISE", ""),
}

PLAN_SEAT_LIMITS = {
    "free": 3,
    "pro": 25,
    "enterprise": 10_000,
}

if stripe and STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY


def is_billing_configured() -> bool:
    return bool(stripe and STRIPE_SECRET_KEY)


def create_checkout_session(*, agency_id: str, agency_name: str, plan: str, customer_email: str,
                             existing_stripe_customer_id: str = None) -> dict:
    if not is_billing_configured():
        return {"configured": False}
    if plan not in PLAN_PRICE_IDS or not PLAN_PRICE_IDS[plan]:
        return {"configured": False, "error": f"No Stripe price configured for plan '{plan}'"}

    session = stripe.checkout.Session.create(
        mode="subscription",
        payment_method_types=["card"],
        line_items=[{"price": PLAN_PRICE_IDS[plan], "quantity": 1}],
        customer=existing_stripe_customer_id,
        customer_email=customer_email if not existing_stripe_customer_id else None,
        client_reference_id=agency_id,
        metadata={"agency_id": agency_id, "agency_name": agency_name, "plan": plan},
        success_url=f"{APP_BASE_URL}/billing?checkout=success",
        cancel_url=f"{APP_BASE_URL}/billing?checkout=cancelled",
    )
    return {"configured": True, "checkout_url": session.url}


def create_billing_portal_session(*, stripe_customer_id: str) -> dict:
    if not is_billing_configured():
        return {"configured": False}
    session = stripe.billing_portal.Session.create(
        customer=stripe_customer_id, return_url=f"{APP_BASE_URL}/billing",
    )
    return {"configured": True, "portal_url": session.url}


def construct_webhook_event(payload: bytes, sig_header: str):
    if not is_billing_configured() or not STRIPE_WEBHOOK_SECRET:
        return None
    try:
        return stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
    except Exception as e:
        print(f"[billing:error] Invalid webhook signature: {e}")
        return None
