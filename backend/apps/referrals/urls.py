from django.urls import path

from . import views

urlpatterns = [
    path("", views.ReferralListCreateView.as_view()),
    path("<int:pk>/cancel/", views.ReferralCancelView.as_view()),
]
