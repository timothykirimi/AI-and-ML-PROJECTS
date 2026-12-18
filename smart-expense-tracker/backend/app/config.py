import os
from pathlib import Path

from dotenv import load_dotenv


# Load backend/.env for local development. Production deployments should use
# their secret manager or process environment instead.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DATABASE_URL = os.getenv(
    # Local development can run without Docker/PostgreSQL. Deployments should
    # provide DATABASE_URL explicitly (docker-compose already does this).
    "DATABASE_URL", "sqlite:///./expense_tracker.db"
)
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
WARNING_THRESHOLD = 80.0   # % of budget -> warning (matches interview guide Q4)
EXCEEDED_THRESHOLD = 100.0
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
FLW_SECRET_KEY = os.getenv("FLW_SECRET_KEY", "")
FIREBASE_SERVICE_ACCOUNT_JSON = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "")
FIREBASE_SERVICE_ACCOUNT_FILE = os.getenv("FIREBASE_SERVICE_ACCOUNT_FILE", "")

# Safaricom Daraja STK Push settings. Keep these values on the backend only.
MPESA_CONSUMER_KEY = os.getenv("MPESA_CONSUMER_KEY", "")
MPESA_CONSUMER_SECRET = os.getenv("MPESA_CONSUMER_SECRET", "")
MPESA_SHORTCODE = os.getenv("MPESA_SHORTCODE", "")
MPESA_PASSKEY = os.getenv("MPESA_PASSKEY", "")
MPESA_CALLBACK_URL = os.getenv("MPESA_CALLBACK_URL", "")
MPESA_ENVIRONMENT = os.getenv("MPESA_ENVIRONMENT", "sandbox").lower()
