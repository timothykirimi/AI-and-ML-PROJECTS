from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import PaymentAttempt, User
from ..schemas import (
    MpesaPaymentStatusOut,
    MpesaStkPushIn,
    MpesaStkPushOut,
    PaymentCheckoutIn,
    PaymentCheckoutOut,
)
from ..services import (
    PaymentServiceError,
    create_hosted_checkout,
    mpesa_result,
    query_mpesa_payment_status,
    request_mpesa_stk_push,
)

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("/success", response_class=HTMLResponse, include_in_schema=False)
def payment_success(request: Request):
    payment_status = request.query_params.get("status", "").lower()
    if payment_status in {"cancelled", "canceled", "failed"}:
        return """<!doctype html><html><body>
<script>alert("Payment was cancelled or failed. No payment was completed.");</script>
<h2>Payment not completed</h2><p>You can return to Smart Expense Tracker.</p>
</body></html>"""
    return "<h2>Payment submitted</h2><p>You can return to Smart Expense Tracker.</p>"


@router.get("/cancel", response_class=HTMLResponse, include_in_schema=False)
def payment_cancel():
    return """<!doctype html><html><body>
<script>alert("Payment cancelled. No payment was completed.");</script>
<h2>Payment cancelled</h2><p>No payment was completed.</p>
</body></html>"""


@router.post("/mpesa/callback", include_in_schema=False)
def mpesa_callback(payload: dict, db: Session = Depends(get_db)):
    """Store Daraja's asynchronous result for the app to display."""
    callback = payload.get("Body", {}).get("stkCallback", {})
    checkout_request_id = callback.get("CheckoutRequestID")
    result_code = callback.get("ResultCode")
    if checkout_request_id is not None and isinstance(result_code, int):
        attempt = db.scalar(
            select(PaymentAttempt).where(
                PaymentAttempt.checkout_request_id == checkout_request_id
            )
        )
        if attempt is not None:
            attempt.status, attempt.message = mpesa_result(
                result_code, callback.get("ResultDesc", "")
            )
            db.commit()
    return {"ResultCode": 0, "ResultDesc": "Accepted"}


@router.post("/mpesa/stk-push", response_model=MpesaStkPushOut)
def mpesa_stk_push(
    data: MpesaStkPushIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Ask Safaricom to show an M-Pesa PIN prompt on the customer's phone."""
    try:
        result = request_mpesa_stk_push(data, user)
        db.add(
            PaymentAttempt(
                checkout_request_id=result["checkout_request_id"],
                user_id=user.id,
            )
        )
        db.commit()
        return result
    except PaymentServiceError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


@router.get(
    "/mpesa/{checkout_request_id}", response_model=MpesaPaymentStatusOut
)
def mpesa_payment_status(
    checkout_request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempt = db.scalar(
        select(PaymentAttempt).where(
            PaymentAttempt.checkout_request_id == checkout_request_id,
            PaymentAttempt.user_id == user.id,
        )
    )
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment request not found")
    if attempt.status == "pending":
        try:
            result = query_mpesa_payment_status(checkout_request_id)
        except PaymentServiceError as exc:
            raise HTTPException(exc.status_code, exc.message) from exc
        if result is not None:
            attempt.status, attempt.message = result
            db.commit()
    return {"status": attempt.status, "message": attempt.message}


@router.post("/checkout", response_model=PaymentCheckoutOut)
def create_checkout(data: PaymentCheckoutIn, user: User = Depends(get_current_user)):
    """Create a hosted checkout session; raw card data never reaches this API."""
    try:
        return create_hosted_checkout(data, user)
    except PaymentServiceError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
