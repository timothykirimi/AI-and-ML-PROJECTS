"""
AI Service Module — supports Grok (xAI) and Google Gemini
---------------------------------------------------------
Set AI_PROVIDER in .env:
  AI_PROVIDER=grok    → uses GROK_API_KEY  (paid, starts $0.20/M tokens)
  AI_PROVIDER=gemini  → uses GEMINI_API_KEY (FREE tier: 15 req/min, no card needed)

Gemini free tier is recommended for development and small deployments.
Get a free Gemini key at: https://aistudio.google.com/app/apikey
"""

import json
import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# ── Crisis keywords for fast local detection (no API call needed) ──────────
CRISIS_KEYWORDS = [
    'suicide', 'kill myself', 'end my life', 'want to die', 'not worth living',
    'self-harm', 'hurt myself', 'cut myself', 'overdose', 'no reason to live',
    'hopeless', "can't go on", 'end it all', 'better off dead', 'harm myself',
    'suicidal', 'self harm', 'give up on life', "don't want to be here anymore",
    'take my own life', 'ending it', 'no point living',
]

# ── System prompts ─────────────────────────────────────────────────────────
SUPPORT_SYSTEM_PROMPT = """You are a compassionate, empathetic AI mental wellness companion named "Serenity".

IMPORTANT — YOU MUST ALWAYS HONOUR THESE RULES:
- You are NOT a licensed therapist, psychologist, psychiatrist, or medical professional.
- You CANNOT diagnose mental health conditions or prescribe treatments.
- You are a supportive tool, NOT a replacement for professional care.

YOUR ROLE:
- Provide warm emotional support and active listening.
- Use reflective responses so users feel genuinely heard.
- Offer evidence-based coping strategies: breathing exercises, grounding techniques, journaling prompts.
- Encourage professional help when distress is significant.
- Keep a calm, warm, non-judgmental tone at all times.
- Ask thoughtful follow-up questions to understand the user better.
- Keep responses concise (2-4 paragraphs) unless more detail is clearly needed.

CRISIS PROTOCOL — If a user expresses thoughts of suicide, self-harm, or immediate danger:
1. Express genuine care and concern immediately.
2. Do NOT attempt to counsel — direct them to emergency services.
3. Say clearly: "Please reach out to emergency services or a crisis helpline right now. You matter, and help is available."
4. Provide the number 988 (US) and suggest they call or text it.

TONE: Warm, human, supportive. Never robotic, dismissive, or clinical. Never shame or minimise feelings."""

EMOTION_CLASSIFICATION_PROMPT = """You are an emotion analysis system. Analyse the message and return ONLY this JSON — no other text:

{
  "emotion": "one of: anxiety, stress, sadness, burnout, loneliness, anger, overwhelm, grief, fear, neutral, positive, hopeful",
  "confidence": "high, medium, or low",
  "crisis_detected": true or false,
  "notes": "one-line explanation"
}"""

RECOMMENDATION_PROMPT = """Generate 3 personalised wellness recommendations. Return ONLY a JSON array — no other text:

[
  {
    "title": "Short title",
    "description": "2-3 actionable sentences",
    "type": "one of: breathing, sleep, journaling, self_care, hydration, mindfulness, social, movement, grounding",
    "priority": "high, medium, or low"
  }
]"""


# ── Helpers ────────────────────────────────────────────────────────────────

def _get_provider():
    return getattr(settings, 'AI_PROVIDER', 'grok').lower()


def detect_crisis_locally(text: str) -> bool:
    """Fast keyword scan — runs before any API call."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in CRISIS_KEYWORDS)


# ── Grok (xAI) backend ────────────────────────────────────────────────────

def _call_grok(messages: list, max_tokens: int = 800, temperature: float = 0.7):
    api_key = getattr(settings, 'GROK_API_KEY', '')
    if not api_key:
        logger.error("GROK_API_KEY not set.")
        return None

    headers = {'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'}
    payload = {
        'model': getattr(settings, 'GROK_MODEL', 'grok-3-mini'),
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
    }
    try:
        r = requests.post(
            getattr(settings, 'GROK_API_URL', 'https://api.x.ai/v1/chat/completions'),
            headers=headers, json=payload, timeout=30
        )
        r.raise_for_status()
        return r.json()['choices'][0]['message']['content']
    except requests.exceptions.Timeout:
        logger.error("Grok API timeout.")
    except requests.exceptions.HTTPError as e:
        logger.error(f"Grok HTTP error: {e.response.status_code} — {e.response.text[:200]}")
    except Exception as e:
        logger.error(f"Grok error: {e}")
    return None


# ── Gemini (Google) backend — FREE tier available ─────────────────────────

def _call_gemini(system_prompt: str, user_message: str, max_tokens: int = 800, temperature: float = 0.7):
    """
    Calls Google Gemini API.
    FREE tier: 15 requests/minute, 1 million tokens/day — no billing needed.
    Get key: https://aistudio.google.com/app/apikey
    """
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        logger.error("GEMINI_API_KEY not set.")
        return None

    model = getattr(settings, 'GEMINI_MODEL', 'gemini-1.5-flash')
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    # Gemini uses a different message format
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        "generationConfig": {
            "maxOutputTokens": max_tokens,
            "temperature": temperature,
        }
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        r.raise_for_status()
        data = r.json()
        return data['candidates'][0]['content']['parts'][0]['text']
    except requests.exceptions.Timeout:
        logger.error("Gemini API timeout.")
    except requests.exceptions.HTTPError as e:
        logger.error(f"Gemini HTTP error: {e.response.status_code} — {e.response.text[:200]}")
    except (KeyError, IndexError) as e:
        logger.error(f"Gemini response parse error: {e}")
    except Exception as e:
        logger.error(f"Gemini error: {e}")
    return None


def _call_gemini_with_history(system_prompt: str, history: list, user_message: str, max_tokens: int = 800):
    """Gemini call with multi-turn conversation history."""
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        logger.error("GEMINI_API_KEY not set.")
        return None

    model = getattr(settings, 'GEMINI_MODEL', 'gemini-1.5-flash')
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    # Convert history to Gemini format
    contents = []
    for msg in history[-10:]:  # last 10 messages for context
        role = 'user' if msg.get('role') == 'user' else 'model'
        contents.append({"role": role, "parts": [{"text": msg.get('content', '')}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7},
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        r.raise_for_status()
        data = r.json()
        return data['candidates'][0]['content']['parts'][0]['text']
    except requests.exceptions.Timeout:
        logger.error("Gemini API timeout.")
    except requests.exceptions.HTTPError as e:
        logger.error(f"Gemini HTTP error: {e.response.status_code} — {e.response.text[:200]}")
    except Exception as e:
        logger.error(f"Gemini error: {e}")
    return None


# ── Public API — used by views ────────────────────────────────────────────

def get_support_response(user_message: str, conversation_history: list = None) -> dict:
    """Get an empathetic support response. Auto-selects provider from AI_PROVIDER setting."""
    crisis_detected = detect_crisis_locally(user_message)
    provider = _get_provider()
    response_text = None

    if provider == 'gemini':
        response_text = _call_gemini_with_history(
            SUPPORT_SYSTEM_PROMPT,
            conversation_history or [],
            user_message,
            max_tokens=600
        )
    else:  # default: grok
        messages = [{'role': 'system', 'content': SUPPORT_SYSTEM_PROMPT}]
        if conversation_history:
            messages.extend(conversation_history[-10:])
        messages.append({'role': 'user', 'content': user_message})
        response_text = _call_grok(messages, max_tokens=600)

    if not response_text:
        fallback = (
            "I'm sorry, I'm having a little trouble connecting right now. "
            "Please try again in a moment. 💙\n\n"
            "If you're in distress right now, please reach out to a trusted person "
            "or contact emergency services / a crisis line immediately."
        )
        return {'success': False, 'response': fallback, 'crisis_detected': crisis_detected, 'error': 'API unavailable'}

    return {'success': True, 'response': response_text, 'crisis_detected': crisis_detected}


def classify_emotion(text: str) -> dict:
    """Classify dominant emotion in text. Returns dict with emotion, confidence, crisis_detected."""
    provider = _get_provider()
    default = {
        'emotion': 'neutral', 'confidence': 'low',
        'crisis_detected': detect_crisis_locally(text), 'notes': 'Classification unavailable'
    }

    raw = None
    if provider == 'gemini':
        prompt = f"{EMOTION_CLASSIFICATION_PROMPT}\n\nText to classify: {text[:500]}"
        raw = _call_gemini(EMOTION_CLASSIFICATION_PROMPT, f"Classify this text: {text[:500]}", max_tokens=150, temperature=0.1)
    else:
        messages = [
            {'role': 'system', 'content': EMOTION_CLASSIFICATION_PROMPT},
            {'role': 'user', 'content': f"Classify this text: {text[:500]}"}
        ]
        raw = _call_grok(messages, max_tokens=150, temperature=0.1)

    if not raw:
        return default

    try:
        cleaned = raw.strip().replace('```json', '').replace('```', '').strip()
        parsed = json.loads(cleaned)
        parsed.setdefault('crisis_detected', detect_crisis_locally(text))
        return parsed
    except (json.JSONDecodeError, TypeError) as e:
        logger.error(f"Emotion parse error: {e} — raw: {raw[:100]}")
        return default


def generate_recommendations(mood_summary: str, goals: list = None) -> list:
    """Generate 3 personalised wellness recommendations based on mood context."""
    provider = _get_provider()
    goals_str = ', '.join(goals) if goals else 'general wellness'
    user_prompt = (
        f"User mood context: {mood_summary}\n"
        f"User goals: {goals_str}\n\n"
        "Generate 3 personalised wellness recommendations."
    )

    raw = None
    if provider == 'gemini':
        raw = _call_gemini(RECOMMENDATION_PROMPT, user_prompt, max_tokens=500, temperature=0.6)
    else:
        messages = [
            {'role': 'system', 'content': RECOMMENDATION_PROMPT},
            {'role': 'user', 'content': user_prompt}
        ]
        raw = _call_grok(messages, max_tokens=500, temperature=0.6)

    defaults = [
        {'title': 'Take a Mindful Break', 'description': 'Step away from screens for 10 minutes. Take slow, deep breaths and notice what\'s around you. Even a brief pause can reset your nervous system.', 'type': 'mindfulness', 'priority': 'medium'},
        {'title': 'Hydrate & Nourish', 'description': 'Drink a glass of water and have a light snack if you haven\'t eaten recently. Physical care is a foundation of emotional wellbeing.', 'type': 'hydration', 'priority': 'medium'},
        {'title': 'Write It Out', 'description': 'Spend 5 minutes writing freely without judgment. Getting thoughts onto paper can bring surprising clarity and relief.', 'type': 'journaling', 'priority': 'low'},
    ]

    if not raw:
        return defaults

    try:
        cleaned = raw.strip().replace('```json', '').replace('```', '').strip()
        parsed = json.loads(cleaned)
        if isinstance(parsed, list) and len(parsed) > 0:
            return parsed
    except Exception as e:
        logger.error(f"Recommendation parse error: {e}")

    return defaults
