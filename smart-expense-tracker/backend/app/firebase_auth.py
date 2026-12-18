import json
import os

import firebase_admin
from firebase_admin import auth, credentials

from .config import FIREBASE_SERVICE_ACCOUNT_FILE, FIREBASE_SERVICE_ACCOUNT_JSON


def _ensure_initialized() -> None:
    try:
        firebase_admin.get_app()
        return
    except ValueError:
        pass

    if FIREBASE_SERVICE_ACCOUNT_JSON:
        credential = credentials.Certificate(json.loads(FIREBASE_SERVICE_ACCOUNT_JSON))
    elif FIREBASE_SERVICE_ACCOUNT_FILE:
        credential = credentials.Certificate(FIREBASE_SERVICE_ACCOUNT_FILE)
    else:
        raise RuntimeError(
            "Firebase Admin is not configured. Set FIREBASE_SERVICE_ACCOUNT_JSON or "
            "FIREBASE_SERVICE_ACCOUNT_FILE."
        )
    firebase_admin.initialize_app(credential, {"projectId": os.getenv("FIREBASE_PROJECT_ID", "") or None})


def verify_id_token(id_token: str) -> dict:
    _ensure_initialized()
    return auth.verify_id_token(id_token)
