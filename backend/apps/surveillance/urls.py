from django.urls import path

from . import views

urlpatterns = [
    path("areas/", views.AreaListView.as_view()),
    path("", views.OverviewView.as_view()),
    path("alerts/<int:pk>/", views.AlertUpdateView.as_view()),
    path("admin/areas/", views.AreaAdminView.as_view()),
]
