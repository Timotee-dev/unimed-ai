from django.contrib import admin

from .models import CampusArea, OutbreakAlert


@admin.register(CampusArea)
class CampusAreaAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "order")


@admin.register(OutbreakAlert)
class OutbreakAlertAdmin(admin.ModelAdmin):
    list_display = ("signal", "area", "count", "window_start", "status")
    list_filter = ("signal", "status")
