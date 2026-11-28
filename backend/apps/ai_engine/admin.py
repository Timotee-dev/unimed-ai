from django.contrib import admin

from .models import AIModelVersion, RedFlagRule


@admin.register(AIModelVersion)
class AIModelVersionAdmin(admin.ModelAdmin):
    list_display = ("version", "algorithm", "is_active", "clinical_validation_status", "trained_at")
    list_filter = ("is_active", "clinical_validation_status")
    readonly_fields = ("artifact_sha256", "knowledge_fingerprint", "metrics", "training_summary", "trained_at")


@admin.register(RedFlagRule)
class RedFlagRuleAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "level", "review_status", "is_active")
    list_filter = ("level", "review_status", "is_active")
    search_fields = ("code", "title")
