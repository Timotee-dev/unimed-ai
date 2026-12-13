from django.contrib import admin

from .models import Booking, Workshop


class BookingInline(admin.TabularInline):
    model = Booking
    extra = 0
    fields = ["reference", "full_name", "phone", "status", "payment_method", "amount_paid"]
    readonly_fields = ["reference"]


@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ["title", "starts_at", "venue", "capacity", "price", "is_published"]
    inlines = [BookingInline]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["reference", "full_name", "phone", "workshop", "status", "amount_paid"]
    list_filter = ["status", "workshop"]
    search_fields = ["reference", "full_name", "phone", "email"]
