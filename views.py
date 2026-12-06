import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone
from .models import ChatSession, ChatMessage, EMOTION_CHOICES
from .ai_service import get_support_response, classify_emotion, detect_crisis_locally
from safety.models import CrisisFlag


VALID_EMOTIONS = {value for value, _ in EMOTION_CHOICES}
CRISIS_RESPONSE = (
    "I'm really sorry you're going through this. Your safety matters, and you "
    "should not face this alone. Please contact emergency services or a crisis "
    "helpline right now, or go to the nearest emergency department. If you are "
    "in Kenya, you can call Befrienders Kenya at 0800 723 253. If you are in the "
    "US or Canada, call or text 988. If possible, move away from anything you "
    "could use to hurt yourself and ask someone you trust to stay with you."
)


def _safe_emotion(emotion_data):
    """Return an emotion that is safe to persist in the constrained model field."""
    emotion = emotion_data.get('emotion') if isinstance(emotion_data, dict) else None
    if emotion not in VALID_EMOTIONS:
        return 'neutral'
    return emotion


@login_required
def chat_home(request):
    sessions = ChatSession.objects.filter(user=request.user).order_by('-started_at')[:20]
    return render(request, 'chatbot/chat_home.html', {'sessions': sessions})


@login_required
def new_session(request):
    session = ChatSession.objects.create(user=request.user, title='New Conversation')
    return redirect('chatbot:session', session_id=session.id)


@login_required
def chat_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    messages = session.messages.all()
    recent_sessions = ChatSession.objects.filter(user=request.user).order_by('-started_at')[:20]
    return render(request, 'chatbot/session.html', {
        'session': session,
        'messages': messages,
        'recent_sessions': recent_sessions,
    })
@login_required
@require_POST
def send_message(request):
    try:
        data       = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError('JSON body must be an object')
        session_id = data.get('session_id')
        user_text  = data.get('message', '').strip()
    except (json.JSONDecodeError, KeyError, AttributeError, TypeError, ValueError):
        return JsonResponse({'error': 'Invalid request'}, status=400)

    if not user_text:
        return JsonResponse({'error': 'Message cannot be empty'}, status=400)
    if len(user_text) > 2000:
        return JsonResponse({'error': 'Message too long (max 2000 characters)'}, status=400)

    session  = get_object_or_404(ChatSession, id=session_id, user=request.user)
    user_msg = ChatMessage.objects.create(session=session, sender='user', content=user_text)
    local_crisis = detect_crisis_locally(user_text)

    # ── FIX: order descending, slice, then reverse in Python ──────────────
    recent_messages = (
        session.messages
        .exclude(id=user_msg.id)
        .order_by('-timestamp')[:10]
    )
    history = [
        {
            'role':    'user' if msg.sender == 'user' else 'assistant',
            'content': msg.content,
        }
        for msg in reversed(list(recent_messages))
    ]
    # ──────────────────────────────────────────────────────────────────────

    ai_result = get_support_response(user_text, history)
    raw_response = ai_result.get('response') if isinstance(ai_result, dict) else None
    ai_text = raw_response.strip() if isinstance(raw_response, str) else ''
    crisis_detected = local_crisis or (
        bool(ai_result.get('crisis_detected')) if isinstance(ai_result, dict) else False
    )

    # Never show a normal conversational answer when the local safety check or
    # provider classifier has identified a crisis. The local result is the
    # authoritative signal because it is available even when the API is wrong
    # or unavailable.
    if crisis_detected:
        ai_text = CRISIS_RESPONSE
    elif not ai_text:
        ai_text = (
            "I’m sorry, but I couldn’t generate a reliable response right now. "
            "Please try again in a moment, or reach out to someone you trust."
        )

    emotion_data     = classify_emotion(user_text)
    detected_emotion = _safe_emotion(emotion_data)
    is_crisis        = crisis_detected or (
        bool(emotion_data.get('crisis_detected'))
        if isinstance(emotion_data, dict) else False
    )

    if is_crisis:
        ai_text = CRISIS_RESPONSE

    ChatMessage.objects.create(
        session          = session,
        sender           = 'ai',
        content          = ai_text,
        ai_response_raw  = json.dumps(ai_result),
        detected_emotion = detected_emotion,
        crisis_flagged   = is_crisis,
    )

    user_msg.detected_emotion = detected_emotion
    user_msg.crisis_flagged   = is_crisis
    user_msg.save()

    if session.messages.filter(sender='user').count() == 1:
        session.title = user_text[:60] + ('...' if len(user_text) > 60 else '')

    if is_crisis and not session.flagged_crisis:
        session.flagged_crisis = True
        CrisisFlag.objects.create(
            user                 = request.user,
            session              = session,
            trigger_text_excerpt = user_text[:200],
            severity             = 'high' if crisis_detected else 'medium',
        )

    session.dominant_emotion = detected_emotion
    session.save()

    return JsonResponse({
        'response':      ai_text,
        'emotion':       detected_emotion,
        'crisis':        is_crisis,
        'session_title': session.title,
    })

@login_required
@require_POST
def end_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    session.is_active = False
    session.ended_at = timezone.now()
    session.save()
    return JsonResponse({'status': 'ok'})


@login_required
def delete_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    if request.method == 'POST':
        session.delete()
        return redirect('chatbot:home')
    return render(request, 'chatbot/confirm_delete.html', {'session': session})
