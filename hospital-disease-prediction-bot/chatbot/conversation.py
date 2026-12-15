"""Controlled chatbot conversation logic (plan 4.24 and 4.25).

Stages
  1 Welcome -> 2 Symptom collection -> 3 Follow-ups (duration, severity,
  associated symptoms) -> 4 Confirmation -> 5 Emergency screening ->
  6 Prediction request -> 7 Results display

The conversation is rule-based (no external AI service). State is kept on the
ChatSession row so interrupted conversations can be resumed.
"""
import re

from . import emergency, prediction_service
from .models import Symptom, Disease, Prediction

# Stage names (stored in ChatSession.stage)
SYMPTOMS, DURATION, SEVERITY, ASSOCIATED = 'symptoms', 'duration', 'severity', 'associated'
CONFIRM, EMERGENCY_CHECK, PREDICT = 'confirm', 'emergency_check', 'predict'
COMPLETED, EMERGENCY = 'completed', 'emergency'

MAX_RETRIES = 3

WELCOME = (
    "Hello, I'm the Hospital Disease Prediction Bot. 👋\n\n"
    "I can ask you about your symptoms and give a preliminary health-screening result with general "
    "information and next steps.\n\n"
    "Important: I am NOT a doctor. My results are possibilities, not confirmed diagnoses, and I never "
    "prescribe medication. In an emergency call 999 or 112.\n\n"
    "To begin, please describe the symptoms you are experiencing (for example: \"fever, headache and "
    "tiredness\")."
)

# canonical symptom -> phrases that mean it. Extra symptoms can be added in the
# admin (Symptom table) and are matched by name automatically.
SYMPTOM_SYNONYMS = {
    'fever': ['fever', 'high temperature', 'feverish', 'temperature'],
    'chills': ['chills', 'shivering', 'shivers'],
    'headache': ['headache', 'head ache', 'head pain', 'migraine', 'my head hurts'],
    'cough': ['cough', 'coughing'],
    'sore throat': ['sore throat', 'throat pain', 'painful throat', 'scratchy throat'],
    'runny nose': ['runny nose', 'running nose', 'blocked nose', 'stuffy nose', 'nasal congestion'],
    'sneezing': ['sneezing', 'sneeze'],
    'fatigue': ['fatigue', 'tired', 'tiredness', 'exhausted', 'weakness', 'weak', 'lethargy', 'no energy'],
    'nausea': ['nausea', 'nauseous', 'feel sick'],
    'vomiting': ['vomiting', 'vomit', 'throwing up'],
    'diarrhea': ['diarrhea', 'diarrhoea', 'loose stool', 'watery stool'],
    'constipation': ['constipation', 'constipated'],
    'abdominal pain': ['abdominal pain', 'stomach pain', 'stomach ache', 'stomachache', 'belly pain',
                       'tummy ache', 'cramps'],
    'loss of appetite': ['loss of appetite', 'no appetite', 'not hungry', 'poor appetite'],
    'muscle pain': ['muscle pain', 'body aches', 'body pain', 'muscle ache', 'aching muscles', 'myalgia'],
    'joint pain': ['joint pain', 'painful joints', 'joint ache', 'arthralgia', 'swollen joints'],
    'back pain': ['back pain', 'backache', 'lower back pain'],
    'dizziness': ['dizziness', 'dizzy', 'lightheaded', 'light-headed', 'vertigo'],
    'rash': ['rash', 'skin rash', 'red spots', 'hives'],
    'itching': ['itching', 'itchy', 'itch'],
    'skin lesions': ['skin lesion', 'blisters', 'boils', 'skin sores', 'pimples', 'acne'],
    'sweating': ['sweating', 'night sweats', 'sweaty'],
    'weight loss': ['weight loss', 'losing weight'],
    'weight gain': ['weight gain', 'gaining weight'],
    'increased thirst': ['excessive thirst', 'increased thirst', 'very thirsty'],
    'frequent urination': ['frequent urination', 'urinating often', 'peeing a lot'],
    'painful urination': ['painful urination', 'burning urination', 'burning when i urinate', 'pain when urinating'],
    'blurred vision': ['blurred vision', 'blurry vision'],
    'eye redness': ['red eyes', 'eye redness', 'itchy eyes', 'watery eyes', 'eye pain'],
    'ear pain': ['ear pain', 'earache', 'ear ache'],
    'toothache': ['toothache', 'tooth pain'],
    'swollen lymph nodes': ['swollen glands', 'swollen lymph nodes'],
    'jaundice': ['jaundice', 'yellow eyes', 'yellow skin'],
    'palpitations': ['palpitations', 'racing heart', 'fast heartbeat', 'heart pounding'],
    'swelling': ['swelling', 'swollen'],
    'wheezing': ['wheezing', 'wheeze'],
    'insomnia': ['insomnia', 'cannot sleep', "can't sleep", 'trouble sleeping'],
    'anxiety': ['anxiety', 'anxious', 'panic'],
    'depressed mood': ['depressed', 'depression', 'feeling low', 'sadness', 'hopeless'],
    'stiff neck': ['stiff neck', 'neck stiffness'],
    'heartburn': ['heartburn', 'acid reflux', 'indigestion'],
}

YES = {'yes', 'y', 'yeah', 'yep', 'yup', 'correct', 'right', 'sure', 'ok', 'okay', 'confirm',
       'confirmed', 'that is correct', "that's correct", 'i do', 'i have'}
NO = {'no', 'n', 'nope', 'nah', 'none', 'nothing', 'incorrect', 'wrong', 'not really',
      'i do not', "i don't", 'no other', 'no others', 'nothing else', 'none of them', 'no thanks'}


# ── helpers ──────────────────────────────────────────────────────────────

def _norm(text):
    return re.sub(r"\s+", " ", text.lower().strip().strip('.!?'))


def is_yes(text):
    t = _norm(text)
    return t in YES or t.startswith(('yes', 'yeah', 'yep'))


def is_no(text):
    t = _norm(text)
    return t in NO or t.startswith(('no ', 'nope', 'none'))


def extract_symptoms(text):
    """Return canonical symptom names mentioned (and not negated) in text."""
    low = text.lower()
    found = []
    table = dict(SYMPTOM_SYNONYMS)
    try:
        for name in Symptom.objects.filter(is_active=True).values_list('name', flat=True):
            table.setdefault(name.lower(), [name.lower()])
    except Exception:  # DB not ready (e.g. during tests/migrations)
        pass
    for canonical, phrases in table.items():
        for ph in phrases:
            for m in re.finditer(r"\b" + re.escape(ph) + r"\b", low):
                if not emergency.is_negated(low, m.start()):
                    if canonical not in found:
                        found.append(canonical)
                    break
            if canonical in found:
                break
    return found


_NUM_WORDS = r"\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|few|couple of|several"
_DURATION_RE = re.compile(rf"\b({_NUM_WORDS})\s*(minute|hour|day|week|month|year)s?\b", re.I)
_DURATION_WORDS = {
    'today': 'less than a day', 'this morning': 'less than a day', 'tonight': 'less than a day',
    'last night': 'about 1 day', 'yesterday': 'about 1 day', 'this week': 'a few days',
    'few days': 'a few days', 'a while': 'a long time', 'long time': 'a long time',
    'ages': 'a long time', 'since morning': 'less than a day',
}


def parse_duration(text):
    m = _DURATION_RE.search(text)
    if m:
        return m.group(0).lower()
    low = text.lower()
    for k, v in _DURATION_WORDS.items():
        if k in low:
            return v
    return None


def parse_severity(text):
    low = text.lower()
    m = re.search(r"\b(10|[1-9])\b(?:\s*/\s*10)?", low)
    if m:
        n = int(m.group(1))
        return 'mild' if n <= 3 else 'moderate' if n <= 6 else 'severe'
    if re.search(r"\b(severe|very bad|unbearable|terrible|extreme|worst|intense|serious)\b", low):
        return 'severe'
    if re.search(r"\b(moderate|medium|average|so-so|manageable)\b", low):
        return 'moderate'
    if re.search(r"\b(mild|slight|light|little|minor|not bad|small)\b", low):
        return 'mild'
    return None


def _join(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _reply(text, stage, quick=None, **extra):
    return {'reply': text, 'stage': stage, 'quick_replies': quick or [],
            'emergency': False, 'prediction': None, **extra}


def _go(session, stage):
    session.stage = stage
    session.retries = 0


def _retry(session):
    """Count a failed attempt; True once the patient has had enough tries."""
    session.retries += 1
    return session.retries >= MAX_RETRIES


# ── emergency handling ───────────────────────────────────────────────────

def _trigger_emergency(session, kind):
    session.stage = EMERGENCY
    session.status = 'emergency'
    session.flagged_emergency = True
    session.emergency_type = kind
    return _reply(emergency.response_for(kind), EMERGENCY, [], emergency=True, emergency_type=kind)


# ── stage handlers ───────────────────────────────────────────────────────

def welcome():
    return _reply(WELCOME, SYMPTOMS)


def _h_symptoms(session, text):
    found = extract_symptoms(text)
    if not found:
        if _retry(session):
            return _reply(
                "I'm still unable to recognise a specific symptom. Please consider speaking to a "
                "healthcare professional directly, or start a new consultation and try listing your "
                "symptoms one by one (e.g. \"cough\", \"fever\").", SYMPTOMS, ['Start again'])
        return _reply(
            "I couldn't identify a specific symptom in that. Could you describe what you feel using "
            "simple words, for example \"fever, headache and tiredness\"?", SYMPTOMS)
    session.symptoms = sorted(set(session.symptoms) | set(found))
    session.symptom_description = (session.symptom_description + " " + text).strip()[:2000]
    _go(session, DURATION)
    return _reply(f"Thank you. I've noted: {_join(session.symptoms)}.\n\nHow long have you had these "
                  "symptoms?", DURATION, ['Today', '2 days', '1 week', 'More than 2 weeks'])


def _h_duration(session, text):
    dur = parse_duration(text)
    if not dur:
        if _retry(session):
            dur = 'not specified'
        else:
            return _reply("Sorry, I didn't catch that. Please say how long, e.g. \"2 days\", "
                          "\"1 week\" or \"since yesterday\".", DURATION,
                          ['Today', '2 days', '1 week', 'More than 2 weeks'])
    session.duration = dur
    _go(session, SEVERITY)
    return _reply("How severe are the symptoms? You can say mild, moderate or severe, or give a number "
                  "from 1 (very light) to 10 (worst imaginable).", SEVERITY, ['Mild', 'Moderate', 'Severe'])


def _h_severity(session, text):
    sev = parse_severity(text)
    if not sev:
        if _retry(session):
            sev = 'not specified'
        else:
            return _reply("Please choose mild, moderate or severe (or a number from 1 to 10).",
                          SEVERITY, ['Mild', 'Moderate', 'Severe'])
    session.severity = sev
    _go(session, ASSOCIATED)
    return _reply("Are you experiencing any other symptoms or anything else that seems relevant (for "
                  "example, recent travel, known conditions, or something that makes it better or "
                  "worse)? Reply \"no\" if not.", ASSOCIATED, ['No'])


def _summary(session):
    lines = [
        "Here is what I have collected:",
        f"• Symptoms: {_join(session.symptoms)}",
        f"• Duration: {session.duration or 'not specified'}",
        f"• Severity: {session.severity or 'not specified'}",
    ]
    if session.additional_info:
        lines.append(f"• Additional information: {session.additional_info[:200]}")
    lines.append("\nIs this correct?")
    return "\n".join(lines)


def _h_associated(session, text):
    if not is_no(text):
        extra = extract_symptoms(text)
        if extra:
            session.symptoms = sorted(set(session.symptoms) | set(extra))
        session.additional_info = text.strip()[:500]
        session.symptom_description = (session.symptom_description + " " + text).strip()[:2000]
    _go(session, CONFIRM)
    return _reply(_summary(session), CONFIRM, ['Yes, that is correct', 'No, I want to change it'])


def _h_confirm(session, text):
    if is_yes(text):
        _go(session, EMERGENCY_CHECK)
        return _reply(
            "Before I continue, a quick safety check. Do you currently have any of the following: "
            f"{emergency.EMERGENCY_QUESTION_ITEMS}?", EMERGENCY_CHECK, ['Yes', 'No'])
    if is_no(text) or 'change' in text.lower():
        session.symptoms, session.symptom_description, session.additional_info = [], '', ''
        _go(session, SYMPTOMS)
        return _reply("No problem. Let's correct it. Please describe your symptoms again.", SYMPTOMS)
    return _reply("Please reply \"yes\" if the summary is correct, or \"no\" to change it.\n\n"
                  + _summary(session), CONFIRM, ['Yes, that is correct', 'No, I want to change it'])


def _h_emergency_check(session, text):
    if is_yes(text):
        return _trigger_emergency(session, 'medical')
    if is_no(text):
        return _run_prediction(session)
    return _reply("Please answer \"yes\" or \"no\": do you currently have any serious warning signs "
                  f"({emergency.EMERGENCY_QUESTION_ITEMS})?", EMERGENCY_CHECK, ['Yes', 'No'])


def _disease_info(name):
    d = Disease.objects.filter(name__iexact=name, reviewed=True).first()
    if not d:
        return ''
    parts = [p for p in (d.description, d.preventive_info, d.guidance) if p]
    return "\n   ".join(parts)


def _next_steps(session):
    steps = ["Book an appointment with a doctor or visit a health facility so a professional can assess you "
             "and confirm what is going on."]
    if session.severity == 'severe':
        steps.insert(0, "Because you rated your symptoms as severe, please seek medical care as soon as "
                        "possible (ideally today).")
    if session.duration and re.search(r"\b(week|month|year)|long time", session.duration):
        steps.append("Your symptoms have lasted a while, so do not delay a check-up.")
    steps.append("Do not start or stop any medication based on this result. Only a clinician can advise on treatment.")
    steps.append("If symptoms suddenly worsen or you develop chest pain, trouble breathing, confusion or "
                 "heavy bleeding, call 999/112 immediately.")
    return steps


def _run_prediction(session):
    _go(session, PREDICT)
    result = prediction_service.predict(session.symptoms, session.duration, session.severity,
                                        session.symptom_description)
    if result.get('status') != 'success':
        return _reply("I'm sorry, the prediction service is not available right now, so I can't give a "
                      "screening result. Your answers are saved. Type \"retry\" to try again, or please "
                      "see a healthcare professional.", PREDICT, ['Retry'])

    preds = result['predictions']
    Prediction.objects.create(
        session=session, predicted_conditions=preds,
        model_version=preds[0].get('model_version', ''),
        assessment={'symptoms': session.symptoms, 'duration': session.duration,
                    'severity': session.severity, 'additional_info': session.additional_info},
        disclaimer=result['disclaimer'],
    )
    session.status = 'completed'
    session.stage = COMPLETED

    lines = ["Based on the symptoms you reported, these are POSSIBLE conditions that may be worth "
             "discussing with a doctor (not a diagnosis):\n"]
    for i, p in enumerate(preds, 1):
        pct = round(p.get('probability', 0) * 100)
        lines.append(f"{i}. {p['disease']} (model match score: {pct}%)")
        info = _disease_info(p['disease'])
        if info:
            lines.append(f"   {info}")
    if preds[0].get('probability', 1) < 0.3:
        lines.append("\nThe model's confidence is low for this combination of symptoms, so please treat "
                     "these results with extra caution.")
    lines.append("\nRecommended next steps:")
    lines += [f"• {s}" for s in _next_steps(session)]
    lines.append(f"\n⚠️ {result['disclaimer']}")
    lines.append("\nYou can start a new consultation at any time.")
    request_input = result.get('request_input', {
        'symptoms': list(session.symptoms),
        'duration': session.duration,
        'severity': session.severity,
        'description': session.symptom_description,
    })
    return _reply("\n".join(lines), COMPLETED, ['Start a new consultation'],
                  prediction={'predictions': preds, 'disclaimer': result['disclaimer'],
                              'request_input': request_input})


def _h_predict(session, text):
    return _run_prediction(session)


def _h_completed(session, text):
    return _reply("This consultation is complete. Please start a new consultation if you'd like to "
                  "check different symptoms. Remember to see a healthcare professional about your "
                  "results.", COMPLETED, ['Start a new consultation'])


def _h_emergency(session, text):
    return _reply(emergency.response_for(session.emergency_type or 'medical'), EMERGENCY, [],
                  emergency=True, emergency_type=session.emergency_type)


HANDLERS = {
    SYMPTOMS: _h_symptoms, DURATION: _h_duration, SEVERITY: _h_severity, ASSOCIATED: _h_associated,
    CONFIRM: _h_confirm, EMERGENCY_CHECK: _h_emergency_check, PREDICT: _h_predict,
    COMPLETED: _h_completed, EMERGENCY: _h_emergency,
}


def handle_message(session, text):
    """Process one patient message and return the bot reply dict.

    Caller is responsible for saving `session` afterwards.
    """
    if session.stage != EMERGENCY:
        hit = emergency.screen(text)
        if hit:
            return _trigger_emergency(session, hit[0])
    handler = HANDLERS.get(session.stage, _h_symptoms)
    return handler(session, text)
