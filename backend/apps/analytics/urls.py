from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view()),
    path("users/", views.UserListView.as_view()),
    path("users/<int:pk>/", views.UserDetailView.as_view()),
    path("verifications/", views.VerificationListView.as_view()),
    path("verifications/<int:pk>/decide/", views.VerificationDecisionView.as_view()),
    path("verifications/<int:pk>/document/", views.VerificationDocumentView.as_view()),
    path("screenings/", views.ScreeningListView.as_view()),
    path("screenings/<uuid:pk>/access/", views.ScreeningAccessView.as_view()),
    path("ai-models/", views.ModelListView.as_view()),
    path("ai-models/<int:pk>/activate/", views.ModelActivateView.as_view()),
    path("rules/", views.RuleListView.as_view()),
    path("rules/<int:pk>/review/", views.RuleReviewView.as_view()),
    path("first-aid/", views.FirstAidReviewListView.as_view()),
    path("first-aid/<int:pk>/review/", views.FirstAidReviewView.as_view()),
    path("translations/", views.TranslationListView.as_view()),
    path("translations/<int:pk>/<str:lang>/", views.TranslationSaveView.as_view()),
    path("questions/", views.QuestionListView.as_view()),
    path("questions/<int:pk>/", views.QuestionDetailView.as_view()),
    path("conditions/", views.ConditionListView.as_view()),
    path("conditions/<int:pk>/toggle/", views.ConditionToggleView.as_view()),
    path("reports/", views.ReportListView.as_view()),
    path("reports/<int:pk>/resolve/", views.ReportResolveView.as_view()),
    path("audit-logs/", views.AuditLogView.as_view()),
    path("messages/", views.ContactMessageListView.as_view()),
]
