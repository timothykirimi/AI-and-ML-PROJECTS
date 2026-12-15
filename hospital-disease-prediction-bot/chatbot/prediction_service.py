"""Client for the Python disease-prediction service (plan 4.12, 6.1, 6.2).

Two modes:
  * ML_SERVICE_URL set  -> POST the request to the separate Python service
                           (ml-model/predict.py --serve).
  * otherwise           -> load the Joblib model directly from ML_MODEL_PATH.

Request :  {"symptoms": [...], "duration": "2 days", "severity": "moderate", "description": "..."}
Response:  {"status": "success", "predictions": [{"disease", "probability", "model_version"}],
            "disclaimer": "..."}
"""
import logging
from pathlib import Path

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "This is not a medical diagnosis. It is a preliminary screening result and must be "
    "confirmed by a qualified healthcare professional."
)
_cache = {'path': None, 'mtime': None, 'bundle': None}


def _model_path() -> Path:
    default = Path(settings.BASE_DIR) / 'ml-model' / 'trained-models' / 'disease_model.joblib'
    return Path(getattr(settings, 'ML_MODEL_PATH', default))


def _load_bundle():
    import joblib
    path = _model_path()
    if not path.exists():
        raise FileNotFoundError(f"Trained model not found at {path}. Run ml-model/train.py first.")
    mtime = path.stat().st_mtime
    if _cache['path'] != str(path) or _cache['mtime'] != mtime:
        _cache.update(path=str(path), mtime=mtime, bundle=joblib.load(path))
    return _cache['bundle']


def _to_text(symptoms, duration, severity, description):
    parts = []
    if description:
        parts.append(description)
    if symptoms:
        parts.append("I have " + ", ".join(symptoms) + ".")
    return " ".join(parts).strip()


def _predict_local(payload: dict, top_k: int = 3) -> dict:
    bundle = _load_bundle()
    text = _to_text(payload['symptoms'], payload.get('duration'), payload.get('severity'),
                    payload.get('description'))
    pipe = bundle['pipeline']
    probs = pipe.predict_proba([text])[0]
    ranked = sorted(zip(pipe.classes_, probs), key=lambda x: x[1], reverse=True)[:top_k]
    return {
        'status': 'success',
        'request_input': {
            'symptoms': list(payload['symptoms']),
            'duration': str(payload.get('duration', '') or '')[:100],
            'severity': str(payload.get('severity', '') or '')[:20],
            'description': str(payload.get('description', '') or '')[:2000],
        },
        'predictions': [
            {'disease': str(label), 'probability': round(float(p), 4),
             'model_version': str(bundle.get('version', '1.0'))}
            for label, p in ranked
        ],
        'disclaimer': DISCLAIMER,
    }


def predict(symptoms: list, duration: str = '', severity: str = '', description: str = '') -> dict:
    """Validate, send to the prediction service and return its structured response."""
    symptoms = [s.strip().lower() for s in (symptoms or []) if isinstance(s, str) and s.strip()]
    if not symptoms:
        return {'status': 'error', 'message': 'No symptoms supplied.'}
    payload = {'symptoms': symptoms, 'duration': duration or '', 'severity': severity or '',
               'description': (description or '')[:2000]}

    service_url = getattr(settings, 'ML_SERVICE_URL', '')
    try:
        if service_url:
            r = requests.post(service_url, json=payload, timeout=15)
            r.raise_for_status()
            data = r.json()
        else:
            data = _predict_local(payload)
    except Exception as exc:  # service down, model missing, bad response ...
        logger.error("Prediction service error: %s", exc)
        return {'status': 'error', 'message': 'Prediction service unavailable.'}

    if data.get('status') != 'success' or not data.get('predictions'):
        return {'status': 'error', 'message': data.get('message', 'No prediction returned.')}
    data.setdefault('request_input', payload)
    data.setdefault('disclaimer', DISCLAIMER)
    return data
