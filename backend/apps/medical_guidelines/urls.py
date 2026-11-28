from django.urls import path

from . import views

urlpatterns = [
    path("education/", views.EducationListView.as_view()),
    path("education/<slug:code>/", views.EducationDetailView.as_view()),
    path("conditions/", views.SupportedConditionsView.as_view()),
]
