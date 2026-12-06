from django.db import models
from django.contrib.auth.models import User


EMOTION_CHOICES = [
    ('anxiety', 'Anxiety'), ('stress', 'Stress'), ('sadness', 'Sadness'),
    ('burnout', 'Burnout'), ('loneliness', 'Loneliness'), ('anger', 'Anger'),
    ('overwhelm', 'Overwhelm'), ('grief', 'Grief'), ('fear', 'Fear'),
    ('neutral', 'Neutral'), ('positive', 'Positive'), ('hopeful', 'Hopeful'),
]


class ChatSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='chat_sessions')
    title = models.CharField(max_length=200, default='New Conversation')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    summary = models.TextField(blank=True)
    dominant_emotion = models.CharField(max_length=20, choices=EMOTION_CHOICES, blank=True)
    flagged_crisis = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.user.username} - {self.title}"

    def get_message_count(self):
        return self.messages.filter(sender='user').count()


class ChatMessage(models.Model):
    SENDER_CHOICES = [('user', 'User'), ('ai', 'AI')]

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES)
    content = models.TextField()
    ai_response_raw = models.TextField(blank=True)
    detected_emotion = models.CharField(max_length=20, choices=EMOTION_CHOICES, blank=True)
    crisis_flagged = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"[{self.sender}] {self.content[:50]}"
