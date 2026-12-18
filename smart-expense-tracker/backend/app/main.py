from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from . import models  # noqa: F401  (register tables)
from .database import Base, engine
from .routers import auth, budgets, categories, expenses, payments, reports

app = FastAPI(title="Smart Expense Tracker API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def on_startup() -> None:
    # Fine for the project demo; use Alembic migrations for production.
    Base.metadata.create_all(bind=engine)
    # Keep existing local SQLite databases compatible after adding payment details.
    columns = {column["name"] for column in inspect(engine).get_columns("expenses")}
    if "payment_details" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE expenses ADD COLUMN payment_details VARCHAR(120)"))


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


for r in (auth.router, categories.router, expenses.router, payments.router, budgets.router, reports.router):
    app.include_router(r)
