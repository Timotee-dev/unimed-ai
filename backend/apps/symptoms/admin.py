from django.contrib import admin

from .models import Symptom


@admin.register(Symptom)
class SymptomAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "category", "is_red_flag", "is_active")
    list_filter = ("category", "is_red_flag", "is_active")
    search_fields = ("name", "code")
