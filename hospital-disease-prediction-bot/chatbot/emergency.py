"""Emergency screening (plan 4.24 Stage 5 and 9.4).

Runs on EVERY patient message, before any prediction. Simple keyword rules
are used deliberately so the safety check never depends on an external API or
on the ML model.
"""
import re

EMERGENCY_NUMBERS = "In Kenya call 999 or 112 (or go to the nearest emergency department)."

MEDICAL_WARNING_SIGNS = [
    'chest pain', 'chest tightness', 'pain in my chest', 'crushing chest',
    'difficulty breathing', 'trouble breathing', 'hard to breathe', "can't breathe",
    'cannot breathe', 'short of breath', 'shortness of breath', 'gasping',
    'severe bleeding', "won't stop bleeding", 'bleeding heavily', 'heavy bleeding',
    'coughing blood', 'coughing up blood', 'vomiting blood', 'blood in vomit',
    'unconscious', 'passed out', 'fainted', 'unresponsive', 'seizure', 'convulsion',
    'face drooping', 'slurred speech', 'sudden weakness', 'sudden numbness',
    'sudden confusion', 'worst headache of my life', 'stiff neck and fever',
    'swelling of my throat', 'throat swelling', 'swollen tongue', 'anaphylaxis',
    'severe allergic reaction', 'severe abdominal pain', 'severe stomach pain',
    'blue lips', 'poisoned', 'swallowed poison', 'overdose',
]

SELF_HARM_SIGNS = [
    'suicide', 'suicidal', 'kill myself', 'end my life', 'want to die', 'not worth living',
    'self-harm', 'self harm', 'hurt myself', 'harm myself', 'cut myself',
    'no reason to live', "can't go on", 'end it all', 'better off dead',
    'take my own life', 'no point living', "don't want to be here anymore",
]

EMERGENCY_QUESTION_ITEMS = (
    "chest pain or pressure, severe difficulty breathing, severe bleeding, fainting or loss of "
    "consciousness, a seizure, sudden weakness/numbness or slurred speech, coughing or vomiting blood, "
    "swelling of the face or throat, or confusion"
)

MEDICAL_EMERGENCY_RESPONSE = (
    "⚠️ What you describe may be a medical emergency. Please seek urgent medical help NOW rather than "
    "waiting for a screening result.\n\n"
    f"{EMERGENCY_NUMBERS} If you can, ask someone to stay with you or take you to hospital. "
    "Do not drive yourself.\n\n"
    "This assistant cannot diagnose you or treat an emergency."
)

SELF_HARM_RESPONSE = (
    "I'm really sorry you're going through this. Your safety matters, and you should not face this "
    "alone. Please contact emergency services or a crisis helpline right now, or go to the nearest "
    "emergency department. If you are in Kenya, you can call Befrienders Kenya at 0800 723 253 or "
    "emergency services on 999/112. If you are in the US or Canada, call or text 988. If possible, "
    "move away from anything you could use to hurt yourself and ask someone you trust to stay with you."
)

_NEGATORS = re.compile(
    r"\b(no|not|without|never|denies|neither|nor|free of|don't have|dont have|do not have|"
    r"haven't|have not|didn't|did not|isn't|is not)\b"
)


def is_negated(text: str, start: int) -> bool:
    """True if the phrase starting at `start` is preceded by a nearby negation ("no fever")."""
    before = text[max(0, start - 40):start].lower()
    before = re.split(r"[.,;!?]|\bbut\b|\bhowever\b", before)[-1]
    last_words = " ".join(before.split()[-4:])
    return bool(_NEGATORS.search(last_words))


def _find(text: str, phrases, check_negation=True):
    low = text.lower()
    for p in phrases:
        idx = low.find(p)
        while idx != -1:
            if not (check_negation and is_negated(low, idx)):
                return p
            idx = low.find(p, idx + 1)
    return None


def screen(text: str):
    """Return ('mental'|'medical', matched_phrase) or None."""
    # Self-harm statements are never skipped because of negation wording.
    hit = _find(text, SELF_HARM_SIGNS, check_negation=False)
    if hit:
        return 'mental', hit
    hit = _find(text, MEDICAL_WARNING_SIGNS)
    if hit:
        return 'medical', hit
    return None


def response_for(kind: str) -> str:
    return SELF_HARM_RESPONSE if kind == 'mental' else MEDICAL_EMERGENCY_RESPONSE
