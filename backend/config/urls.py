from django.conf import settings
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "UNIMED AI administration"
admin.site.site_title = "UNIMED AI"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/users/", include("apps.users.urls")),
    path("api/symptoms/", include("apps.symptoms.urls")),
    path("api/health/", include("apps.medical_guidelines.urls")),
    path("api/screenings/", include("apps.screenings.urls")),
    path("api/referrals/", include("apps.referrals.urls")),
    path("api/professionals/", include("apps.professionals.urls")),
    path("api/notifications/", include("apps.notifications.urls")),
    path("api/admin/", include("apps.analytics.urls")),
    path("api/care/", include("apps.care.urls")),
    path("api/surveillance/", include("apps.surveillance.urls")),
    path("api/workshops/", include("apps.workshops.urls")),
]

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
