from django.contrib import admin

from .models import HealthcareProfessional, ProfessionalVerification


@admin.register(HealthcareProfessional)
class HealthcareProfessionalAdmin(admin.ModelAdmin):
    list_display = ("user", "profession", "regulator", "license_number", "is_verified", "accepting_cases")
    list_filter = ("profession", "is_verified")
    search_fields = ("user__email", "license_number")


@admin.register(ProfessionalVerification)
class ProfessionalVerificationAdmin(admin.ModelAdmin):
    list_display = ("professional", "status", "submitted_at", "reviewed_at")
    list_filter = ("status",)
