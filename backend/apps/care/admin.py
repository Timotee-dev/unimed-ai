from django.contrib import admin

from .models import HealthFacility


@admin.register(HealthFacility)
class HealthFacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "town", "phone", "open_24h", "has_emergency_unit", "verified_on", "is_active")
    list_filter = ("kind", "town", "open_24h", "is_active")
    search_fields = ("name", "address")
