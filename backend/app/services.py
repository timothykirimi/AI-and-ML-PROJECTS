import base64
import uuid
from datetime import date, datetime

import httpx

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import (
    EXCEEDED_THRESHOLD,
    FLW_SECRET_KEY,
    MPESA_CALLBACK_URL,
    MPESA_CONSUMER_KEY,
    MPESA_CONSUMER_SECRET,
    MPESA_ENVIRONMENT,
    MPESA_PASSKEY,
    MPESA_SHORTCODE,
    STRIPE_SECRET_KEY,
    WARNING_THRESHOLD,
)
from .models import Budget, Category, Expense, User
from .schemas import MpesaStkPushIn, PaymentCheckoutIn


def month_key(d: date) -> str:
    return d.strftime("%Y-%m")


def month_bounds(month: str) -> tuple[date, date]:
    """Return [start, end) dates for a YYYY-MM string."""
    y, m = int(month[:4]), int(month[5:7])
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return start, end


def previous_months(month: str, n: int) -> list[str]:
    y, m = int(month[:4]), int(month[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def spent_in_month(
    db: Session, user_id: int, month: str, category_id: int | None = None
) -> float:
    start, end = month_bounds(month)
    q = select(func.coalesce(func.sum(Expense.amount), 0)).where(
        Expense.user_id == user_id, Expense.spent_on >= start, Expense.spent_on < end
    )
    if category_id is not None:
        q = q.where(Expense.category_id == category_id)
    return float(db.scalar(q) or 0)


def level_for(percent: float) -> str:
    if percent >= EXCEEDED_THRESHOLD:
        return "exceeded"
    if percent >= WARNING_THRESHOLD:
        return "warning"
    return "ok"


def budget_status(db: Session, b: Budget) -> dict:
    spent = spent_in_month(db, b.user_id, b.month, b.category_id)
    limit = float(b.limit_amount)
    percent = round(spent / limit * 100, 1) if limit else 0.0
    return {
        "id": b.id,
        "month": b.month,
        "category_id": b.category_id,
        "category_name": b.category.name if b.category else "Overall",
        "limit_amount": limit,
        "spent": spent,
        "percent": percent,
        "status": level_for(percent),
    }


def budget_statuses(db: Session, user_id: int, month: str) -> list[dict]:
    budgets = db.scalars(
        select(Budget).where(Budget.user_id == user_id, Budget.month == month)
    ).all()
    return [budget_status(db, b) for b in budgets]


def alerts_for_expense(
    db: Session, user_id: int, category_id: int | None, spent_on: date
) -> list[dict]:
    """Budget alerts to show right after an expense is saved (80% / 100%)."""
    month = month_key(spent_on)
    alerts = []
    for s in budget_statuses(db, user_id, month):
        if s["category_id"] not in (None, category_id) or s["status"] == "ok":
            continue
        verb = "exceeded" if s["status"] == "exceeded" else "reached"
        alerts.append(
            {
                "scope": s["category_name"],
                "level": s["status"],
                "percent": s["percent"],
                "message": f"You have {verb} {s['percent']:.0f}% of your {s['category_name']} budget "
                f"(KES {s['spent']:,.0f} of KES {s['limit_amount']:,.0f}).",
            }
        )
    return alerts


def user_categories(db: Session, user_id: int) -> list[Category]:
    return list(
        db.scalars(
            select(Category).where(Category.user_id == user_id).order_by(Category.id)
        )
    )


class PaymentServiceError(Exception):
    """Safe, user-facing error raised by a payment provider integration."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def normalise_mpesa_phone(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    elif digits.startswith(("7", "1")):
        digits = "254" + digits
    if len(digits) != 12 or not digits.startswith("254"):
        raise PaymentServiceError("Enter a valid Kenyan M-Pesa number", 422)
    return digits


def _mpesa_access_token(client: httpx.Client, base_url: str) -> str:
    response = client.get(
        f"{base_url}/oauth/v1/generate?grant_type=client_credentials",
        auth=(MPESA_CONSUMER_KEY, MPESA_CONSUMER_SECRET),
    )
    response.raise_for_status()
    access_token = response.json().get("access_token")
    if not access_token:
        raise PaymentServiceError("M-Pesa did not return an access token")
    return access_token


def request_mpesa_stk_push(data: MpesaStkPushIn, user: User) -> dict:
    """Send a Daraja STK Push request without exposing credentials to mobile."""
    required = {
        "MPESA_CONSUMER_KEY": MPESA_CONSUMER_KEY,
        "MPESA_CONSUMER_SECRET": MPESA_CONSUMER_SECRET,
        "MPESA_SHORTCODE": MPESA_SHORTCODE,
        "MPESA_PASSKEY": MPESA_PASSKEY,
        "MPESA_CALLBACK_URL": MPESA_CALLBACK_URL,
    }
    if any(not value for value in required.values()):
        raise PaymentServiceError(
            "M-Pesa is not configured on the server. Add Daraja credentials and a public callback URL.",
            503,
        )

    phone = normalise_mpesa_phone(data.phone_number)
    base_url = (
        "https://api.safaricom.co.ke"
        if MPESA_ENVIRONMENT == "production"
        else "https://sandbox.safaricom.co.ke"
    )
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{MPESA_SHORTCODE}{MPESA_PASSKEY}{timestamp}".encode()
    ).decode()

    try:
        with httpx.Client(timeout=20) as client:
            access_token = _mpesa_access_token(client, base_url)

            response = client.post(
                f"{base_url}/mpesa/stkpush/v1/processrequest",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "BusinessShortCode": MPESA_SHORTCODE,
                    "Password": password,
                    "Timestamp": timestamp,
                    "TransactionType": "CustomerPayBillOnline",
                    "Amount": round(data.amount),
                    "PartyA": phone,
                    "PartyB": MPESA_SHORTCODE,
                    "PhoneNumber": phone,
                    "CallBackURL": MPESA_CALLBACK_URL,
                    "AccountReference": f"expense-{user.id}",
                    "TransactionDesc": data.description or "Expense payment",
                },
            )
            payload = response.json()
            if response.status_code >= 400 or payload.get("ResponseCode") not in (
                None,
                "0",
            ):
                error = payload.get("errorMessage", "M-Pesa request failed")
                lowered_error = error.lower()
                if "insufficient" in lowered_error and (
                    "balance" in lowered_error or "fund" in lowered_error
                ):
                    error = "Insufficient M-Pesa balance. Top up your account and try again."
                elif "cancel" in lowered_error:
                    error = "You cancelled the M-Pesa payment request."
                raise PaymentServiceError(error)
            checkout_request_id = payload.get("CheckoutRequestID")
            if not isinstance(checkout_request_id, str) or not checkout_request_id:
                raise PaymentServiceError("M-Pesa did not return a payment request ID")
            return {
                "message": payload.get(
                    "CustomerMessage", "Check your phone and enter your M-Pesa PIN."
                ),
                "merchant_request_id": payload.get("MerchantRequestID"),
                "checkout_request_id": checkout_request_id,
            }
    except PaymentServiceError:
        raise
    except httpx.HTTPError as exc:
        raise PaymentServiceError("M-Pesa service is unavailable") from exc


def query_mpesa_payment_status(checkout_request_id: str) -> tuple[str, str] | None:
    """Query Daraja when its asynchronous callback has not updated the attempt."""
    base_url = (
        "https://api.safaricom.co.ke"
        if MPESA_ENVIRONMENT == "production"
        else "https://sandbox.safaricom.co.ke"
    )
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(
        f"{MPESA_SHORTCODE}{MPESA_PASSKEY}{timestamp}".encode()
    ).decode()
    try:
        with httpx.Client(timeout=20) as client:
            access_token = _mpesa_access_token(client, base_url)
            response = client.post(
                f"{base_url}/mpesa/stkpushquery/v1/query",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "BusinessShortCode": MPESA_SHORTCODE,
                    "Password": password,
                    "Timestamp": timestamp,
                    "CheckoutRequestID": checkout_request_id,
                },
            )
            response.raise_for_status()
            payload = response.json()
            result_code = payload.get("ResultCode")
            if result_code is None:
                return None
            return mpesa_result(
                int(result_code), str(payload.get("ResultDesc") or "")
            )
    except PaymentServiceError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise PaymentServiceError("Could not check the M-Pesa payment status.") from exc


def mpesa_result(result_code: int, result_desc: str) -> tuple[str, str]:
    if result_code == 0:
        return "success", "M-Pesa payment completed successfully."
    if result_code == 1032:
        return "cancelled", "You cancelled the M-Pesa payment request."
    if result_code == 1:
        return (
            "insufficient_balance",
            "Insufficient M-Pesa balance. Top up your account and try again.",
        )
    if result_code == 1037:
        return "failed", "The M-Pesa request timed out. Please try again."
    return "failed", result_desc or "M-Pesa payment failed. Please try again."


def create_hosted_checkout(data: PaymentCheckoutIn, user: User) -> dict:
    """Create a hosted card/bank checkout; raw card data never reaches this API."""
    currency = data.currency.upper()
    reference = f"expense-{uuid.uuid4().hex}"

    try:
        with httpx.Client(timeout=20) as client:
            if data.provider == "stripe":
                if not STRIPE_SECRET_KEY:
                    raise PaymentServiceError(
                        "Stripe is not configured on the server.", 503
                    )
                response = client.post(
                    "https://api.stripe.com/v1/checkout/sessions",
                    auth=(
                        STRIPE_SECRET_KEY,
                        "",
                    ),
                    data={
                        "mode": "payment",
                        "line_items[0][price_data][currency]": currency.lower(),
                        "line_items[0][price_data][product_data][name]": data.description,
                        "line_items[0][price_data][unit_amount]": str(
                            round(data.amount * 100)
                        ),
                        "line_items[0][quantity]": "1",
                        "customer_email": user.email,
                        "success_url": data.success_url,
                        "cancel_url": data.cancel_url,
                        "metadata[reference]": reference,
                    },
                )
                payload = response.json()
                if response.status_code >= 400:
                    raise PaymentServiceError(
                        payload.get("error", {}).get(
                            "message", "Stripe checkout failed"
                        )
                    )
                return {
                    "provider": "stripe",
                    "checkout_url": payload["url"],
                    "reference": payload["id"],
                }

            if not FLW_SECRET_KEY:
                raise PaymentServiceError(
                    "Flutterwave is not configured on the server.", 503
                )
            response = client.post(
                "https://api.flutterwave.com/v3/payments",
                headers={
                    "Authorization": f"Bearer {FLW_SECRET_KEY}"
                },
                json={
                    "tx_ref": reference,
                    "amount": data.amount,
                    "currency": currency,
                    "redirect_url": data.success_url,
                    "customer": {"email": user.email, "name": user.full_name},
                    "customizations": {
                        "title": "Smart Expense Tracker",
                        "description": data.description,
                    },
                },
            )
            payload = response.json()
            if response.status_code >= 400 or payload.get("status") != "success":
                raise PaymentServiceError(
                    payload.get("message", "Flutterwave checkout failed")
                )
            return {
                "provider": "flutterwave",
                "checkout_url": payload["data"]["link"],
                "reference": reference,
            }
    except PaymentServiceError:
        raise
    except httpx.HTTPError as exc:
        raise PaymentServiceError("Payment provider is unavailable") from exc
