from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

PaymentMethod = Literal["cash", "mpesa", "card", "other"]
PaymentGateway = Literal["stripe", "flutterwave"]


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class FirebaseSignInIn(BaseModel):
    id_token: str = Field(min_length=100)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: EmailStr


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PaymentCheckoutIn(BaseModel):
    provider: PaymentGateway
    amount: float = Field(gt=0, le=100_000_000)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    description: str = Field(default="Expense payment", max_length=255)
    success_url: str = Field(min_length=1, max_length=2048)
    cancel_url: str = Field(min_length=1, max_length=2048)


class PaymentCheckoutOut(BaseModel):
    provider: PaymentGateway
    checkout_url: str
    reference: str


class MpesaStkPushIn(BaseModel):
    phone_number: str = Field(min_length=9, max_length=15)
    amount: float = Field(gt=0, le=150_000)
    description: str = Field(default="Expense payment", max_length=255)


class MpesaStkPushOut(BaseModel):
    message: str
    merchant_request_id: str | None = None
    checkout_request_id: str


class MpesaPaymentStatusOut(BaseModel):
    status: Literal["pending", "success", "cancelled", "insufficient_balance", "failed"]
    message: str


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    keywords: str = ""


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    keywords: str
    is_default: bool


class ExpenseIn(BaseModel):
    amount: float = Field(gt=0, le=100_000_000)
    description: str = Field(default="", max_length=255)
    category_id: int | None = None          # omitted -> auto-categorized
    payment_method: PaymentMethod = "cash"
    mpesa_ref: str | None = None
    payment_details: str | None = Field(default=None, max_length=120)
    spent_on: date = Field(default_factory=date.today)


class ExpenseOut(BaseModel):
    id: int
    amount: float
    description: str
    category_id: int | None
    category_name: str | None
    payment_method: str
    mpesa_ref: str | None
    payment_details: str | None
    spent_on: date


class AlertOut(BaseModel):
    scope: str                  # category name or "Overall"
    level: Literal["warning", "exceeded"]
    percent: float
    message: str


class ExpenseCreatedOut(BaseModel):
    expense: ExpenseOut
    auto_categorized: bool
    alerts: list[AlertOut]


class SmsIn(BaseModel):
    text: str = Field(min_length=10, max_length=1000)


class ParsedSmsOut(BaseModel):
    amount: float
    description: str
    mpesa_ref: str | None
    spent_on: date
    suggested_category_id: int | None
    suggested_category_name: str | None


class BudgetIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    category_id: int | None = None          # None = overall budget
    limit_amount: float = Field(gt=0)


class BudgetStatusOut(BaseModel):
    id: int
    month: str
    category_id: int | None
    category_name: str
    limit_amount: float
    spent: float
    percent: float
    status: Literal["ok", "warning", "exceeded"]
