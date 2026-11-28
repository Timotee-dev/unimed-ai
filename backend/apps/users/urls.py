from django.urls import path

from . import views

urlpatterns = [
    path("me/", views.MeView.as_view()),
    path("me/consents/", views.ConsentListView.as_view()),
    path("me/consents/<int:pk>/withdraw/", views.ConsentWithdrawView.as_view()),
]
