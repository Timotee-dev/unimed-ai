from django.contrib import admin

from .models import ResultReport, ScreeningQuestion, ScreeningSession


@admin.register(ScreeningQuestion)
class ScreeningQuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "purpose", "kind", "order", "is_active")
    list_filter = ("purpose", "kind", "is_active")
    search_fields = ("text", "code")


@admin.register(ScreeningSession)
class ScreeningSessionAdmin(admin.ModelAdmin):
    # Metadata only. Symptom details are reachable through the audited API, not the admin.
    list_display = ("public_id", "status", "duration", "severity", "created_at")
    list_filter = ("status", "severity")
    fields = ("public_id", "status", "duration", "severity", "round", "model_version", "created_at", "completed_at")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False


@admin.register(ResultReport)
class ResultReportAdmin(admin.ModelAdmin):
    list_display = ("created_at", "reason", "status")
    list_filter = ("reason", "status")
