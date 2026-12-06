"""
AI Service Module — Serenity Mental Health Platform
====================================================
Supports two providers. Set AI_PROVIDER in your .env file:

  AI_PROVIDER=groq    → uses GROQ_API_KEY  (FREE tier available)
                         Fast inference. Models: openai/gpt-oss-120b,
                         llama-3.1-8b-instant, mixtral-8x7b-32768, gemma2-9b-it
                         Get a free key at: https://console.groq.com

  AI_PROVIDER=gemini  → uses GEMINI_API_KEY (FREE tier: 15 req/min)
                         Get a free key at: https://aistudio.google.com/app/apikey

Groq is recommended for development — it is completely free, extremely fast
(tokens stream in milliseconds), and supports powerful open-source LLMs with
no credit card required.

Required .env variables
-----------------------
AI_PROVIDER=groq                              # or gemini

# If using Groq
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxx
GROQ_MODEL=openai/gpt-oss-120b               # optional, this is the default

# If using Gemini
GEMINI_API_KEY=AIzaSyxxxxxxxxxxxxxxxxxxxxxxxxx
GEMINI_MODEL=gemini-1.5-flash                # optional, this is the default
"""

import json
import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# CRISIS KEYWORD LIST
# Fast local scan — runs before any API call so no latency on safety checks.
# ─────────────────────────────────────────────────────────────────────────────
CRISIS_KEYWORDS = [
    'suicide', 'kill myself', 'end my life', 'want to die',
    'not worth living', 'self-harm', 'hurt myself', 'cut myself',
    'overdose', 'no reason to live', 'hopeless', "can't go on",
    'end it all', 'better off dead', 'harm myself', 'suicidal',
    'self harm', 'give up on life', "don't want to be here anymore",
    'take my own life', 'ending it', 'no point living',
]


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPTS
# Each prompt is intentionally separate so they can be tuned independently.
# ─────────────────────────────────────────────────────────────────────────────
SUPPORT_SYSTEM_PROMPT = """You are a compassionate, empathetic AI mental wellness companion named "Serenity".

IMPORTANT — ALWAYS HONOUR THESE RULES:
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
- Keep responses concise (2–4 paragraphs) unless more detail is clearly needed.

CRISIS PROTOCOL — If the user expresses thoughts of suicide, self-harm, or immediate danger:
1. Express genuine care immediately.
2. Do NOT attempt to counsel further — direct them to emergency services.
3. Say clearly: "Please reach out to emergency services or a crisis helpline right now. You matter, and help is available."
4. In Kenya: Befrienders Kenya 0800 723 253. Internationally: 988 (US/Canada).

TONE: Warm, human, supportive. Never robotic, dismissive, or clinical. Never shame or minimise feelings."""

EMOTION_CLASSIFICATION_PROMPT = """You are an emotion analysis system.
Analyse the user message and return ONLY the JSON below — no markdown, no explanation, nothing else:

{
  "emotion": "one of: anxiety, stress, sadness, burnout, loneliness, anger, overwhelm, grief, fear, neutral, positive, hopeful",
  "confidence": "high, medium, or low",
  "crisis_detected": true or false,
  "notes": "one short sentence explaining your choice"
}"""

RECOMMENDATION_PROMPT = """You are a mental wellness coach.
Based on the user's mood context and goals, generate exactly 3 personalised wellness recommendations.
Return ONLY a JSON array — no markdown, no explanation, nothing else:

[
  {
    "title": "Short action-oriented title",
    "description": "2–3 actionable sentences the user can act on immediately",
    "type": "one of: breathing, sleep, journaling, self_care, hydration, mindfulness, social, movement, grounding",
    "priority": "high, medium, or low"
  }
]"""


# ─────────────────────────────────────────────────────────────────────────────
# SHARED HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _get_provider() -> str:
    """Return the active AI provider name from Django settings (set via .env)."""
    return getattr(settings, 'AI_PROVIDER', 'groq').strip().lower()


def detect_crisis_locally(text: str) -> bool:
    """
    Fast local keyword scan — no API call, no latency.
    Always runs first, before sending anything to an external service.
    """
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in CRISIS_KEYWORDS)


def _clean_json_response(raw: str) -> str:
    """
    Strip markdown code fences that some models wrap around JSON output.
    e.g.  ```json\\n{...}\\n```  →  {...}
    """
    cleaned = raw.strip()
    if cleaned.startswith('```'):
        # Remove opening fence (```json or just ```)
        cleaned = cleaned.split('\n', 1)[-1]
    if cleaned.endswith('```'):
        cleaned = cleaned.rsplit('```', 1)[0]
    return cleaned.strip()


# ─────────────────────────────────────────────────────────────────────────────
# GROQ BACKEND
# Groq is OpenAI-API-compatible — same message format, different base URL.
# Free tier: https://console.groq.com
# Recommended models (fast + free):
#   openai/gpt-oss-120b     — recommended quality for support chat
#   llama-3.1-8b-instant     — fastest, good for classification tasks
#   mixtral-8x7b-32768       — long context (32k tokens)
#   gemma2-9b-it             — Google's Gemma 2, very capable
# ─────────────────────────────────────────────────────────────────────────────

# Groq's base URL — do not change unless Groq updates their API
GROQ_BASE_URL = 'https://api.groq.com/openai/v1/chat/completions'

# Default model — override via GROQ_MODEL in .env
GROQ_DEFAULT_MODEL = 'openai/gpt-oss-120b'


def _call_groq(
    messages: list,
    max_tokens: int = 800,
    temperature: float = 0.7,
    json_mode: bool = False,
) -> str | None:
    """
    Send a chat completion request to the Groq API.

    Args:
        messages:    List of dicts with 'role' and 'content' keys.
                     Roles: 'system', 'user', 'assistant'
        max_tokens:  Maximum tokens in the response.
        temperature: 0.0 = deterministic, 1.0 = creative.
                     Use low values (0.1) for classification/JSON tasks.
        json_mode:   If True, sets response_format to JSON object.
                     Only use this when your prompt explicitly asks for JSON.

    Returns:
        The model's reply as a plain string, or None on failure.
    """
    api_key = getattr(settings, 'GROQ_API_KEY', '').strip()
    if not api_key:
        logger.error(
            "GROQ_API_KEY is not set. "
            "Add it to your .env file. "
            "Get a free key at https://console.groq.com"
        )
        return None

    model = getattr(settings, 'GROQ_MODEL', GROQ_DEFAULT_MODEL)

    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
    }

    payload = {
        'model': model,
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'stream': False,  # keep simple — streaming handled at view level if needed
    }

    # Enable JSON mode for classification and recommendation prompts.
    # Note: JSON mode requires the word "json" to appear in the prompt.
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}

    try:
        response = requests.post(
            GROQ_BASE_URL,
            headers=headers,
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        return data['choices'][0]['message']['content']

    except requests.exceptions.Timeout:
        logger.error("Groq API request timed out after 30 seconds.")

    except requests.exceptions.ConnectionError:
        logger.error("Groq API connection error — check your internet connection.")

    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code
        body   = exc.response.text[:300]

        if status == 401:
            logger.error("Groq API: Invalid API key (401). Check GROQ_API_KEY in .env.")
        elif status == 429:
            logger.error("Groq API: Rate limit hit (429). Wait a moment and retry.")
        elif status == 503:
            logger.error("Groq API: Service temporarily unavailable (503).")
        else:
            logger.error(f"Groq API HTTP {status}: {body}")

    except (KeyError, IndexError) as exc:
        logger.error(f"Groq API response parse error: {exc}")

    except Exception as exc:
        logger.error(f"Groq API unexpected error: {exc}")

    return None


def _call_grok(
    messages: list,
    max_tokens: int = 800,
    temperature: float = 0.7,
    json_mode: bool = False,
) -> str | None:
    """Send a chat completion request to xAI's OpenAI-compatible endpoint."""
    api_key = getattr(settings, 'GROK_API_KEY', '').strip()
    if not api_key:
        logger.error("GROK_API_KEY is not set. Add it to your .env file.")
        return None

    payload = {
        'model': getattr(settings, 'GROK_MODEL', 'grok-beta'),
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
    }
    if json_mode:
        payload['response_format'] = {'type': 'json_object'}

    try:
        response = requests.post(
            getattr(settings, 'GROK_API_URL', 'https://api.x.ai/v1/chat/completions'),
            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json',
            },
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except requests.exceptions.Timeout:
        logger.error("Grok API request timed out after 30 seconds.")
    except requests.exceptions.ConnectionError:
        logger.error("Grok API connection error.")
    except requests.exceptions.HTTPError as exc:
        logger.error("Grok API HTTP %s: %s", exc.response.status_code, exc.response.text[:300])
    except (KeyError, IndexError, TypeError) as exc:
        logger.error("Grok API response parse error: %s", exc)
    except Exception as exc:
        logger.error("Grok API unexpected error: %s", exc)
    return None


def _build_groq_messages(system_prompt: str, history: list, user_message: str) -> list:
    """
    Build the messages list for a Groq API call.

    Groq (and OpenAI-compatible APIs) take messages in this format:
      [
        {"role": "system",    "content": "..."},
        {"role": "user",      "content": "..."},
        {"role": "assistant", "content": "..."},
        {"role": "user",      "content": "latest message"},
      ]

    We trim history to the last 10 turns to stay within context limits.
    """
    messages = [{'role': 'system', 'content': system_prompt}]

    # Keep only the last 10 conversation turns (20 messages) for context
    for entry in history[-10:]:
        role    = entry.get('role', 'user')
        content = entry.get('content', '')
        # Normalise role — Groq only accepts 'user' or 'assistant'
        if role not in ('user', 'assistant'):
            role = 'user'
        messages.append({'role': role, 'content': content})

    messages.append({'role': 'user', 'content': user_message})
    return messages


# ─────────────────────────────────────────────────────────────────────────────
# GEMINI BACKEND (Google)
# Free tier: 15 requests/min, 1M tokens/day — no billing required.
# Get key: https://aistudio.google.com/app/apikey
# ─────────────────────────────────────────────────────────────────────────────

GEMINI_DEFAULT_MODEL = 'gemini-1.5-flash'


def _call_gemini(
    system_prompt: str,
    user_message: str,
    max_tokens: int = 800,
    temperature: float = 0.7,
) -> str | None:
    """Single-turn Gemini API call (no history)."""
    api_key = getattr(settings, 'GEMINI_API_KEY', '').strip()
    if not api_key:
        logger.error(
            "GEMINI_API_KEY is not set. "
            "Add it to your .env file. "
            "Get a free key at https://aistudio.google.com/app/apikey"
        )
        return None

    model = getattr(settings, 'GEMINI_MODEL', GEMINI_DEFAULT_MODEL)
    url   = (
        f"https://generativelanguage.googleapis.com/v1beta"
        f"/models/{model}:generateContent?key={api_key}"
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents":           [{"role": "user", "parts": [{"text": user_message}]}],
        "generationConfig": {
            "maxOutputTokens": max_tokens,
            "temperature":     temperature,
        },
    }

    return _execute_gemini_request(url, payload)


def _call_gemini_with_history(
    system_prompt: str,
    history: list,
    user_message: str,
    max_tokens: int = 800,
) -> str | None:
    """Multi-turn Gemini API call with conversation history."""
    api_key = getattr(settings, 'GEMINI_API_KEY', '').strip()
    if not api_key:
        logger.error("GEMINI_API_KEY is not set.")
        return None

    model = getattr(settings, 'GEMINI_MODEL', GEMINI_DEFAULT_MODEL)
    url   = (
        f"https://generativelanguage.googleapis.com/v1beta"
        f"/models/{model}:generateContent?key={api_key}"
    )

    # Gemini uses 'user' and 'model' roles (not 'assistant')
    contents = []
    for entry in history[-10:]:
        role    = entry.get('role', 'user')
        content = entry.get('content', '')
        gemini_role = 'model' if role == 'assistant' else 'user'
        contents.append({"role": gemini_role, "parts": [{"text": content}]})

    contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents":           contents,
        "generationConfig":   {"maxOutputTokens": max_tokens, "temperature": 0.7},
    }

    return _execute_gemini_request(url, payload)


def _execute_gemini_request(url: str, payload: dict) -> str | None:
    """Shared HTTP executor for all Gemini calls."""
    try:
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()
        return data['candidates'][0]['content']['parts'][0]['text']

    except requests.exceptions.Timeout:
        logger.error("Gemini API request timed out after 30 seconds.")

    except requests.exceptions.ConnectionError:
        logger.error("Gemini API connection error.")

    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code
        body   = exc.response.text[:300]

        if status == 400:
            logger.error(f"Gemini API: Bad request (400). Check your payload. {body}")
        elif status == 403:
            logger.error("Gemini API: Invalid or restricted API key (403). Check GEMINI_API_KEY.")
        elif status == 429:
            logger.error("Gemini API: Rate limit hit (429). Free tier is 15 req/min.")
        else:
            logger.error(f"Gemini API HTTP {status}: {body}")

    except (KeyError, IndexError) as exc:
        logger.error(f"Gemini API response parse error: {exc}")

    except Exception as exc:
        logger.error(f"Gemini API unexpected error: {exc}")

    return None


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC API — called by Django views
# These three functions are the only ones your views should import.
# ─────────────────────────────────────────────────────────────────────────────

def get_support_response(user_message: str, conversation_history: list = None) -> dict:
    """
    Get an empathetic AI support response for a user message.

    Args:
        user_message:          The user's latest message string.
        conversation_history:  List of past messages, each a dict with
                               'role' ('user'/'assistant') and 'content'.
                               Pass the last N turns from ChatMessage queryset.

    Returns:
        {
          'success':        bool,
          'response':       str   — the AI reply to show the user,
          'crisis_detected': bool  — True if crisis keywords found locally,
        }

    Usage in views.py:
        from chatbot.ai_service import get_support_response

        result = get_support_response(
            user_message="I feel really anxious today",
            conversation_history=[
                {'role': 'user',      'content': 'Hi'},
                {'role': 'assistant', 'content': 'Hello! How are you?'},
            ]
        )
        if result['crisis_detected']:
            # log CrisisFlag, show emergency UI
            ...
        reply = result['response']
    """
    history           = conversation_history or []
    crisis_detected   = detect_crisis_locally(user_message)
    provider          = _get_provider()
    response_text     = None


    if provider == 'groq':
        messages      = _build_groq_messages(SUPPORT_SYSTEM_PROMPT, history, user_message)
        response_text = _call_groq(messages, max_tokens=600, temperature=0.7)

    elif provider == 'grok':
        messages = _build_groq_messages(SUPPORT_SYSTEM_PROMPT, history, user_message)
        response_text = _call_grok(messages, max_tokens=600, temperature=0.7)

    elif provider == 'gemini':
        response_text = _call_gemini_with_history(
            SUPPORT_SYSTEM_PROMPT, history, user_message, max_tokens=600
        )

    else:
        logger.error(
            f"Unknown AI_PROVIDER: '{provider}'. "
            "Valid options are 'groq', 'grok', or 'gemini'. Check your .env file."
        )

    if not response_text:
        fallback = (
            "I'm sorry, I'm having a little trouble connecting right now. "
            "Please try again in a moment. 💙\n\n"
            "If you are in distress, please reach out to a trusted person "
            "or contact a crisis line immediately:\n"
            "🇰🇪 Befrienders Kenya: 0800 723 253\n"
            "🌍 International: https://www.befrienders.org"
        )
        return {
            'success':        False,
            'response':       fallback,
            'crisis_detected': crisis_detected,
            'error':          'AI service temporarily unavailable',
        }

    return {
        'success':        True,
        'response':       response_text,
        'crisis_detected': crisis_detected,
    }


def classify_emotion(text: str) -> dict:
    """
    Classify the dominant emotion in a piece of text using AI.
    Falls back to a safe default if the API fails or returns malformed JSON.

    Args:
        text:  The text to classify (user message or journal entry).
               Automatically trimmed to 500 chars to save tokens.

    Returns:
        {
          'emotion':        str   — one of the emotion labels in the prompt,
          'confidence':     str   — 'high', 'medium', or 'low',
          'crisis_detected': bool,
          'notes':          str,
        }

    Usage in views.py:
        from chatbot.ai_service import classify_emotion

        result  = classify_emotion(message.content)
        emotion = result['emotion']   # e.g. 'anxiety'
        message.detected_emotion = emotion
        message.save()
    """
    provider = _get_provider()
    safe_text = text[:500]

    default = {
        'emotion':         'neutral',
        'confidence':      'low',
        'crisis_detected': detect_crisis_locally(text),
        'notes':           'Classification unavailable — AI service failed or returned invalid JSON.',
    }

    raw = None

    if provider == 'groq':
        messages = [
            {'role': 'system', 'content': EMOTION_CLASSIFICATION_PROMPT},
            {'role': 'user',   'content': f"Classify this text:\n\n{safe_text}"},
        ]
        # Use low temperature for deterministic classification output
        # Enable json_mode so Groq guarantees a JSON response
        raw = _call_groq(messages, max_tokens=200, temperature=0.1, json_mode=True)

    elif provider == 'grok':
        messages = [
            {'role': 'system', 'content': EMOTION_CLASSIFICATION_PROMPT},
            {'role': 'user', 'content': f"Classify this text:\n\n{safe_text}"},
        ]
        raw = _call_grok(messages, max_tokens=200, temperature=0.1, json_mode=True)

    elif provider == 'gemini':
        raw = _call_gemini(
            system_prompt=EMOTION_CLASSIFICATION_PROMPT,
            user_message=f"Classify this text:\n\n{safe_text}",
            max_tokens=200,
            temperature=0.1,
        )

    if not raw:
        return default

    try:
        parsed = json.loads(_clean_json_response(raw))
        # Ensure crisis_detected is always set (AI might omit it)
        parsed.setdefault('crisis_detected', detect_crisis_locally(text))
        return parsed
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(f"Emotion classification JSON parse error: {exc} | Raw: {raw[:150]}")
        return default


def generate_recommendations(mood_summary: str, goals: list = None) -> list:
    """
    Generate 3 personalised wellness recommendations via AI.
    Falls back to a safe hardcoded list if the API fails.

    Args:
        mood_summary:  A short natural-language description of the user's
                       recent mood, e.g. "Feeling anxious and overwhelmed
                       this week, with poor sleep."
        goals:         List of user's support goal names,
                       e.g. ['Manage Anxiety', 'Better Sleep']

    Returns:
        List of 3 recommendation dicts, each with keys:
          title, description, type, priority

    Usage in views.py:
        from chatbot.ai_service import generate_recommendations

        recs = generate_recommendations(
            mood_summary="Mostly stressed this week due to exams",
            goals=['Manage Anxiety', 'Study Stress'],
        )
        for rec in recs:
            Recommendation.objects.create(user=request.user, **rec)
    """
    provider   = _get_provider()
    goals_str  = ', '.join(goals) if goals else 'general wellness'
    user_prompt = (
        f"User mood context: {mood_summary}\n"
        f"User goals: {goals_str}\n\n"
        "Generate 3 personalised wellness recommendations as a JSON array."
    )

    raw = None

    if provider == 'groq':
        messages = [
            {'role': 'system', 'content': RECOMMENDATION_PROMPT},
            {'role': 'user',   'content': user_prompt},
        ]
        raw = _call_groq(messages, max_tokens=600, temperature=0.6, json_mode=True)

    elif provider == 'grok':
        messages = [
            {'role': 'system', 'content': RECOMMENDATION_PROMPT},
            {'role': 'user', 'content': user_prompt},
        ]
        raw = _call_grok(messages, max_tokens=600, temperature=0.6, json_mode=True)

    elif provider == 'gemini':
        raw = _call_gemini(
            system_prompt=RECOMMENDATION_PROMPT,
            user_message=user_prompt,
            max_tokens=600,
            temperature=0.6,
        )

    # Always have a safe fallback so the feature never breaks
    fallback_recommendations = [
        {
            'title':       'Take a Mindful Break',
            'description': (
                'Step away from screens for 10 minutes. '
                'Take slow, deep breaths and notice what is around you. '
                'Even a brief pause can reset your nervous system.'
            ),
            'type':     'mindfulness',
            'priority': 'medium',
        },
        {
            'title':       'Hydrate & Nourish',
            'description': (
                'Drink a full glass of water and have a light snack '
                'if you have not eaten recently. '
                'Physical care is a foundation of emotional wellbeing.'
            ),
            'type':     'hydration',
            'priority': 'medium',
        },
        {
            'title':       'Write It Out',
            'description': (
                'Spend 5 minutes writing freely without judgment. '
                'Getting thoughts onto paper can bring surprising clarity and relief.'
            ),
            'type':     'journaling',
            'priority': 'low',
        },
    ]

    if not raw:
        return fallback_recommendations

    try:
        parsed = json.loads(_clean_json_response(raw))
        if isinstance(parsed, list) and len(parsed) > 0:
            return parsed
        logger.warning("Recommendation response was valid JSON but not a non-empty list.")
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(f"Recommendation JSON parse error: {exc} | Raw: {raw[:150]}")

    return fallback_recommendations
