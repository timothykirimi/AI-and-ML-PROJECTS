"""Run with:  cd backend && pytest -q   (uses in-memory SQLite, no Postgres needed)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.categorizer import parse_mpesa_sms
from app.database import Base, get_db
from app.main import app
from app.models import PaymentAttempt
from app.routers import payments as payment_routes

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def override_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return TestClient(app)


@pytest.fixture()
def auth(client):
    r = client.post("/auth/register", json={"full_name": "Test User", "email": "t@x.com", "password": "password123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_auth_flow(client, auth):
    assert client.get("/auth/me", headers=auth).json()["email"] == "t@x.com"
    assert client.post("/auth/login", json={"email": "t@x.com", "password": "wrongpass1"}).status_code == 401
    assert client.get("/expenses").status_code == 401


def test_auto_categorization_and_budget_alert(client, auth):
    month = date.today().strftime("%Y-%m")
    client.put("/budgets", json={"month": month, "limit_amount": 1000}, headers=auth)
    r = client.post("/expenses", json={"amount": 850, "description": "Lunch at cafeteria"}, headers=auth)
    body = r.json()
    assert body["auto_categorized"] and body["expense"]["category_name"] == "Food"
    assert body["alerts"][0]["level"] == "warning"          # 85% >= 80%
    r = client.post("/expenses", json={"amount": 200, "description": "matatu fare"}, headers=auth)
    assert r.json()["alerts"][0]["level"] == "exceeded"     # 105%
    assert r.json()["expense"]["category_name"] == "Transport"


def test_reports(client, auth):
    client.post("/expenses", json={"amount": 100, "description": "bread"}, headers=auth)
    s = client.get("/reports/summary", headers=auth).json()
    assert s["total"] == 100 and s["by_category"][0]["name"] == "Food"
    assert len(client.get("/reports/trend?months=3", headers=auth).json()) == 3
    pdf = client.get("/reports/export/pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_users_are_isolated(client, auth):
    e = client.post("/expenses", json={"amount": 50, "description": "tea"}, headers=auth).json()["expense"]
    other = client.post("/auth/register", json={"full_name": "Other", "email": "o@x.com", "password": "password123"})
    h2 = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/expenses/{e['id']}", headers=h2).status_code == 404


def test_mpesa_parser():
    sms = ("QJ12ABC345 Confirmed. Ksh250.00 paid to NAIVAS SUPERMARKET. on 3/12/26 at 2:15 PM. "
           "New M-PESA balance is Ksh1,200.00. Transaction cost, Ksh0.00.")
    p = parse_mpesa_sms(sms)
    assert p["amount"] == 250.0 and p["mpesa_ref"] == "QJ12ABC345"
    assert p["spent_on"] == date(2026, 12, 3) and "Naivas" in p["description"]
    with pytest.raises(ValueError):
        parse_mpesa_sms("QJ12ABC345 Confirmed. You have received Ksh500.00 from JANE.")


@pytest.mark.parametrize(
    ("result_code", "expected_status", "expected_message"),
    [
        (1032, "cancelled", "You cancelled the M-Pesa payment request."),
        (
            1,
            "insufficient_balance",
            "Insufficient M-Pesa balance. Top up your account and try again.",
        ),
    ],
)
def test_mpesa_callback_reports_cancelled_and_insufficient_balance(
    client, auth, result_code, expected_status, expected_message
):
    user_id = client.get("/auth/me", headers=auth).json()["id"]
    checkout_request_id = f"checkout-{result_code}"
    with TestSession() as db:
        db.add(
            PaymentAttempt(
                checkout_request_id=checkout_request_id,
                user_id=user_id,
            )
        )
        db.commit()

    callback = {
        "Body": {
            "stkCallback": {
                "CheckoutRequestID": checkout_request_id,
                "ResultCode": result_code,
                "ResultDesc": "M-Pesa result",
            }
        }
    }
    assert client.post("/payments/mpesa/callback", json=callback).status_code == 200
    response = client.get(
        f"/payments/mpesa/{checkout_request_id}", headers=auth
    )
    assert response.status_code == 200
    assert response.json() == {
        "status": expected_status,
        "message": expected_message,
    }


def test_mpesa_payment_status_is_private_to_requesting_user(client, auth):
    user_id = client.get("/auth/me", headers=auth).json()["id"]
    with TestSession() as db:
        db.add(
            PaymentAttempt(
                checkout_request_id="private-checkout",
                user_id=user_id,
            )
        )
        db.commit()
    other = client.post(
        "/auth/register",
        json={"full_name": "Other User", "email": "other@x.com", "password": "password123"},
    )
    other_auth = {"Authorization": f"Bearer {other.json()['access_token']}"}
    response = client.get(
        "/payments/mpesa/private-checkout", headers=other_auth
    )
    assert response.status_code == 404


def test_hosted_checkout_cancel_page_shows_popup(client):
    response = client.get("/payments/cancel")
    assert response.status_code == 200
    assert "alert(" in response.text and "Payment cancelled" in response.text


def test_pending_mpesa_status_queries_provider(monkeypatch, client, auth):
    user_id = client.get("/auth/me", headers=auth).json()["id"]
    with TestSession() as db:
        db.add(
            PaymentAttempt(
                checkout_request_id="query-checkout",
                user_id=user_id,
            )
        )
        db.commit()
    monkeypatch.setattr(
        payment_routes,
        "query_mpesa_payment_status",
        lambda checkout_request_id: (
            "insufficient_balance",
            "Insufficient M-Pesa balance. Top up your account and try again.",
        ),
    )
    response = client.get("/payments/mpesa/query-checkout", headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_balance"
