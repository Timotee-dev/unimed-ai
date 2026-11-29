from django.urls import path

from . import views

urlpatterns = [
    path("", views.ScreeningListCreateView.as_view()),
    path("follow-ups/", views.FollowUpDueView.as_view()),
    path("<uuid:pk>/follow-up/", views.FollowUpAnswerView.as_view()),
    path("<uuid:pk>/", views.ScreeningDetailView.as_view()),
    path("<uuid:pk>/responses/", views.ScreeningResponsesView.as_view()),
    path("<uuid:pk>/result/", views.ScreeningResultView.as_view()),
    path("<uuid:pk>/result/report/", views.ResultReportView.as_view()),
]
