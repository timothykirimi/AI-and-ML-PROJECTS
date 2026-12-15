from django.contrib import admin
from .models import ChatSession, ChatMessage, Symptom, Disease, Prediction


@admin.register(Symptom)
class SymptomAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active']
    list_filter = ['is_active']
    search_fields = ['name']


@admin.register(Disease)
class DiseaseAdmin(admin.ModelAdmin):
    list_display = ['name', 'reviewed', 'source']
    list_filter = ['reviewed']
    search_fields = ['name', 'description']
    filter_horizontal = ['common_symptoms']
    actions = ['mark_reviewed']

    @admin.action(description='Mark selected as reviewed (visible to patients)')
    def mark_reviewed(self, request, queryset):
        queryset.update(reviewed=True)


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    fields = ['sender', 'content', 'emergency_flagged', 'timestamp']
    readonly_fields = ['sender', 'content', 'emergency_flagged', 'timestamp']
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class PredictionInline(admin.TabularInline):
    model = Prediction
    fields = ['predicted_conditions', 'model_version', 'created_at']
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    """Consultation records for administrators (plan 3.5)."""
    list_display = ['user', 'title', 'status', 'severity', 'flagged_emergency', 'started_at']
    list_filter = ['status', 'flagged_emergency', 'emergency_type', 'is_active']
    search_fields = ['user__username', 'title']
    readonly_fields = ['started_at', 'ended_at']
    inlines = [PredictionInline, ChatMessageInline]


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ['session', 'model_version', 'created_at']
    readonly_fields = ['session', 'predicted_conditions', 'model_version', 'assessment', 'disclaimer', 'created_at']
