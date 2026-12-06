from django.contrib import admin
from .models import ChatSession, ChatMessage


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    fields = ['sender', 'content', 'detected_emotion', 'crisis_flagged', 'timestamp']
    readonly_fields = ['timestamp']
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ['user', 'title', 'dominant_emotion', 'flagged_crisis', 'started_at']
    list_filter = ['flagged_crisis', 'dominant_emotion', 'is_active']
    search_fields = ['user__username', 'title']
    readonly_fields = ['started_at', 'ended_at']
    inlines = [ChatMessageInline]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        # Only show flagged sessions to non-superusers by default
        if not request.user.is_superuser:
            return qs.filter(flagged_crisis=True)
        return qs
