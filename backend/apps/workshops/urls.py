from django.urls import path

from . import views

urlpatterns = [
    path("", views.WorkshopListView.as_view()),
    path("<int:pk>/book/", views.BookView.as_view()),
    path("booking/", views.BookingLookupView.as_view()),
    path("certificate/", views.CertificateView.as_view()),
    path("admin/", views.AdminWorkshopListView.as_view()),
    path("admin/<int:pk>/", views.AdminWorkshopDetailView.as_view()),
    path("admin/<int:pk>/bookings/", views.AdminBookingListView.as_view()),
    path("admin/bookings/<int:pk>/", views.AdminBookingDetailView.as_view()),
]
