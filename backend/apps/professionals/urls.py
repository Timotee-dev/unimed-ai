from django.urls import path

from . import views

urlpatterns = [
    path("apply/", views.ApplyView.as_view()),
    path("me/", views.MyProfessionalProfileView.as_view()),
    path("cases/", views.CaseListView.as_view()),
    path("cases/<int:pk>/", views.CaseDetailView.as_view()),
    path("cases/<int:pk>/claim/", views.CaseClaimView.as_view()),
    path("cases/<int:pk>/review/", views.CaseReviewView.as_view()),
]
