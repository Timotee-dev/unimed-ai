from django.urls import path

from . import views

urlpatterns = [
    path("facilities/", views.FacilityListView.as_view()),
    path("admin/facilities/", views.FacilityAdminListView.as_view()),
    path("admin/facilities/<int:pk>/", views.FacilityAdminDetailView.as_view()),
]
