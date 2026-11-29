from django.contrib import admin

from .models import Condition, ConditionSymptom, FirstAidProtocol, MedicalGuideline


class ConditionSymptomInline(admin.TabularInline):
    model = ConditionSymptom
    extra = 0
    autocomplete_fields = ["symptom"]


@admin.register(Condition)
class ConditionAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "category", "baseline_urgency", "is_active")
    list_filter = ("category", "baseline_urgency", "is_active")
    search_fields = ("name", "code")
    inlines = [ConditionSymptomInline]


@admin.register(MedicalGuideline)
class MedicalGuidelineAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "condition", "review_status", "source_name")
    list_filter = ("kind", "review_status")
    search_fields = ("title", "summary")


@admin.register(FirstAidProtocol)
class FirstAidProtocolAdmin(admin.ModelAdmin):
    list_display = ("title", "severity", "review_status", "order")
    list_filter = ("severity", "review_status")
    search_fields = ("title", "summary")
