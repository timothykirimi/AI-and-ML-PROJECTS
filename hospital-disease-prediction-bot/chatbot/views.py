import json
import logging

from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import conversation
from .models import ChatSession, ChatMessage, Disease

logger = logging.getLogger(__name__)
MAX_MESSAGE_LENGTH = 2000


def signup(request):
    if request.user.is_authenticated:
        return redirect('chatbot:home')
    form = UserCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        # Start the user in the guided bot immediately after account creation.
        return redirect('chatbot:new_session')
    return render(request, 'registration/signup.html', {'form': form})


def _create_welcome(session):
    welcome = conversation.welcome()
    ChatMessage.objects.create(session=session, sender='ai', content=welcome['reply'],
                               payload={'stage': welcome['stage'], 'quick_replies': []})


@login_required
def chat_home(request):
    sessions = ChatSession.objects.filter(user=request.user).order_by('-started_at')[:20]
    return render(request, 'chatbot/chat_home.html', {'sessions': sessions})


@login_required
def new_session(request):
    session = ChatSession.objects.create(user=request.user, title='New Consultation')
    _create_welcome(session)
    return redirect('chatbot:session', session_id=session.id)


@login_required
def chat_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    if not session.messages.exists():
        _create_welcome(session)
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
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError('JSON body must be an object')
        session_id = data.get('session_id')
        user_text = str(data.get('message', '')).strip()
    except (json.JSONDecodeError, TypeError, ValueError):
        return JsonResponse({'error': 'Invalid request'}, status=400)

    if not user_text:
        return JsonResponse({'error': 'Message cannot be empty'}, status=400)
    if len(user_text) > MAX_MESSAGE_LENGTH:
        return JsonResponse({'error': f'Message too long (max {MAX_MESSAGE_LENGTH} characters)'}, status=400)

    # Patients can only ever reach their own consultations.
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)

    ChatMessage.objects.create(session=session, sender='user', content=user_text)
    first_user_message = session.messages.filter(sender='user').count() == 1

    result = conversation.handle_message(session, user_text)
    is_emergency = bool(result.get('emergency'))

    ChatMessage.objects.create(
        session=session, sender='ai', content=result['reply'], emergency_flagged=is_emergency,
        payload={'stage': result['stage'], 'quick_replies': result['quick_replies'],
                 'prediction': result['prediction']},
    )

    if first_user_message:
        session.title = user_text[:60] + ('...' if len(user_text) > 60 else '')
    if is_emergency and not session.ended_at:
        session.ended_at = timezone.now()
        _notify_safety_team(request.user, session, user_text)
    if session.status == 'completed' and not session.ended_at:
        session.ended_at = timezone.now()
    session.save()

    return JsonResponse({
        'response': result['reply'],
        'stage': result['stage'],
        'quick_replies': result['quick_replies'],
        'prediction': result['prediction'],
        'emergency': is_emergency,
        'crisis': is_emergency,          # backwards-compatible key for the existing front end
        'session_title': session.title,
        'completed': session.status == 'completed',
    })


def _notify_safety_team(user, session, text):
    """Record an emergency flag in the optional `safety` app, if it is installed."""
    try:
        from safety.models import CrisisFlag
        CrisisFlag.objects.create(
            user=user, session=session, trigger_text_excerpt=text[:200],
            severity='high' if session.emergency_type == 'mental' else 'medium',
        )
    except Exception as exc:  # app missing or schema differs: never block the safety reply
        logger.info("CrisisFlag not recorded: %s", exc)


@login_required
@require_POST
def end_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    session.is_active = False
    if session.status == 'in_progress':
        session.status = 'abandoned'
    session.ended_at = session.ended_at or timezone.now()
    session.save()
    if request.headers.get('Accept') != 'application/json':
        return redirect('chatbot:consultation_detail', session_id=session.id)
    return JsonResponse({'status': 'ok'})


@login_required
def delete_session(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    if request.method == 'POST':
        session.delete()
        return redirect('chatbot:home')
    return render(request, 'chatbot/confirm_delete.html', {'session': session})


# ── Consultation history (plan 4.20) ─────────────────────────────────────

@login_required
def consultation_history(request):
    sessions = (ChatSession.objects.filter(user=request.user)
                .prefetch_related('predictions').order_by('-started_at'))
    return render(request, 'chatbot/history.html', {'sessions': sessions})


@login_required
def consultation_detail(request, session_id):
    session = get_object_or_404(ChatSession, id=session_id, user=request.user)
    return render(request, 'chatbot/consultation_detail.html', {
        'session': session,
        'messages': session.messages.all(),
        'predictions': session.predictions.all(),
    })


# ── Medical information (plan 3.4) - reviewed entries only ───────────────

@login_required
def disease_list(request):
    diseases = Disease.objects.filter(reviewed=True)
    return render(request, 'chatbot/disease_list.html', {'diseases': diseases})


@login_required
def disease_detail(request, disease_id):
    disease = get_object_or_404(Disease, id=disease_id, reviewed=True)
    return render(request, 'chatbot/disease_detail.html', {'disease': disease})
