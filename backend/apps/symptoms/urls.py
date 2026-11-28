from django.urls import path

from . import views

urlpatterns = [
    path("", views.SymptomListView.as_view()),
    path("understand/", views.UnderstandView.as_view()),
]
