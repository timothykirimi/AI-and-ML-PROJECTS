"""Automated categorization (keyword scoring) and M-Pesa SMS parsing."""
import re
from datetime import date

DEFAULT_CATEGORIES: dict[str, str] = {
    "Food": "food,lunch,dinner,breakfast,cafeteria,naivas,quickmart,carrefour,chicken,nyama,"
            "mandazi,chapati,ugali,supermarket,restaurant,kfc,java,pizza,groceries,milk,bread,tea",
    "Transport": "matatu,boda,uber,bolt,fuel,petrol,taxi,bus,fare,sacco,transport,parking,train",
    "Clothing": "clothes,shoes,shirt,trouser,dress,mitumba,jacket,fashion,tailor,sneakers",
    "Healthcare": "pharmacy,hospital,clinic,doctor,medicine,drugs,dental,nhif,sha,chemist,lab",
    "Leisure": "netflix,cinema,movie,showmax,spotify,club,party,game,betting,outing,concert,airbnb",
    "Education": "tuition,fees,books,stationery,printing,exam,school,course,library,notes",
    "Airtime & Data": "airtime,safaricom,airtel,bundles,wifi,internet",
    "Rent & Utilities": "rent,kplc,tokens,electricity,water,garbage,landlord,gas,deposit",
    "Other": "",
}


def seed_categories(db, user_id: int) -> None:
    from .models import Category
    for name, kw in DEFAULT_CATEGORIES.items():
        db.add(Category(user_id=user_id, name=name, keywords=kw, is_default=True))


def suggest_category_id(description: str, categories) -> int | None:
    """Return the id of the best matching category, falling back to 'Other'."""
    text = description.lower()
    best_id, best_score, other_id = None, 0, None
    for c in categories:
        if c.name == "Other":
            other_id = c.id
        score = sum(1 for k in c.keywords.lower().split(",") if k.strip() and k.strip() in text)
        if score > best_score:
            best_id, best_score = c.id, score
    return best_id if best_id is not None else other_id


_REF = re.compile(r"^\s*([A-Z0-9]{10})\s+Confirmed", re.I)
_AMOUNT = re.compile(r"Ksh\.?\s?([\d,]+(?:\.\d{1,2})?)", re.I)
_DATE = re.compile(r"on\s+(\d{1,2})/(\d{1,2})/(\d{2,4})", re.I)
_TARGET = re.compile(r"(?:paid to|sent to)\s+(.+?)(?:\s+on\s+\d|\.\s|$)", re.I)
_EXPENSE_HINTS = ("paid to", "sent to", "withdraw", "bought")


def parse_mpesa_sms(text: str) -> dict:
    """Parse a typical M-Pesa confirmation SMS. Raises ValueError if it is not an expense."""
    low = text.lower()
    if not any(h in low for h in _EXPENSE_HINTS):
        raise ValueError("This message does not look like an M-Pesa payment.")
    amount_m = _AMOUNT.search(text)
    if not amount_m:
        raise ValueError("Could not find an amount in the message.")
    amount = float(amount_m.group(1).replace(",", ""))
    ref_m = _REF.search(text)
    target_m = _TARGET.search(text)
    description = target_m.group(1).strip().rstrip(".") if target_m else "M-Pesa payment"
    if "withdraw" in low and not target_m:
        description = "M-Pesa cash withdrawal"
    spent_on = date.today()
    d = _DATE.search(text)
    if d:
        day, month, year = int(d.group(1)), int(d.group(2)), int(d.group(3))
        year += 2000 if year < 100 else 0
        try:
            spent_on = date(year, month, day)
        except ValueError:
            pass
    return {
        "amount": amount,
        "description": description.title(),
        "mpesa_ref": ref_m.group(1).upper() if ref_m else None,
        "spent_on": spent_on,
    }
