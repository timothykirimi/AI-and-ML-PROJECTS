from django.conf import settings
from django.db import models


class Symptom(models.Model):
    """Standardised symptom record (plan 4.10 - Symptoms collection)."""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Disease(models.Model):
    """Medical information (plan 3.4 / 4.10 - Diseases collection).

    Content must come from credible sources and be reviewed by a person before
    it is shown to patients, so only rows with reviewed=True are displayed.
    """
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    common_symptoms = models.ManyToManyField(Symptom, blank=True, related_name='diseases')
    preventive_info = models.TextField(blank=True)
    guidance = models.TextField(blank=True, help_text='General health guidance. Never prescribe medication.')
    source = models.CharField(max_length=300, blank=True, help_text='Credible source of the information')
    reviewed = models.BooleanField(default=False, help_text='Only reviewed entries are shown to patients')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class ChatSession(models.Model):
    """A consultation: one guided chatbot conversation (plan 4.10 - Consultations)."""
    STATUS_CHOICES = [
        ('in_progress', 'In progress'),
        ('completed', 'Completed'),
        ('emergency', 'Emergency guidance given'),
        ('abandoned', 'Abandoned'),
    ]
    EMERGENCY_TYPES = [('', 'None'), ('medical', 'Medical warning sign'), ('mental', 'Self-harm / crisis')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_sessions')
    title = models.CharField(max_length=200, default='New Consultation')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='in_progress')
    is_active = models.BooleanField(default=True)

    # Conversation state (plan 4.25 - conversation state management)
    stage = models.CharField(max_length=20, default='symptoms')
    retries = models.PositiveSmallIntegerField(default=0)

    # Structured information collected for the prediction model (plan 6.1)
    symptoms = models.JSONField(default=list, blank=True)
    symptom_description = models.TextField(blank=True)
    duration = models.CharField(max_length=100, blank=True)
    severity = models.CharField(max_length=20, blank=True)
    additional_info = models.TextField(blank=True)

    flagged_emergency = models.BooleanField(default=False)
    emergency_type = models.CharField(max_length=10, choices=EMERGENCY_TYPES, blank=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.user} - {self.title}"

    def get_message_count(self):
        return self.messages.filter(sender='user').count()


class ChatMessage(models.Model):
    SENDER_CHOICES = [('user', 'User'), ('ai', 'Bot')]

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES)
    content = models.TextField()
    payload = models.JSONField(default=dict, blank=True,
                               help_text='Structured response data: quick replies, predictions')
    emergency_flagged = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"[{self.sender}] {self.content[:50]}"


class Prediction(models.Model):
    """Result produced by the ML service (plan 4.10 - Predictions)."""
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='predictions')
    predicted_conditions = models.JSONField(default=list)
    model_version = models.CharField(max_length=50, blank=True)
    assessment = models.JSONField(default=dict, blank=True,
                                  help_text='Symptoms, duration and severity submitted to the model')
    disclaimer = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Prediction for session {self.session_id} ({self.created_at:%Y-%m-%d})"
