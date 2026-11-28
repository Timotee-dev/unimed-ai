from django.contrib import admin

from .models import ConsentRecord, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "sex", "genotype", "updated_at")
    search_fields = ("user__email",)
    # Medical free text is encrypted and deliberately not shown in the admin.
    exclude = ("allergies", "chronic_conditions", "current_medications")


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "version", "granted", "created_at", "withdrawn_at")
    list_filter = ("kind", "granted")
    search_fields = ("user__email",)
