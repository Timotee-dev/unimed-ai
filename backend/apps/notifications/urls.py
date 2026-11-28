from django.urls import path

from . import views

urlpatterns = [
    path("", views.NotificationListView.as_view()),
    path("read/", views.NotificationReadView.as_view()),
    path("<int:pk>/read/", views.NotificationReadView.as_view()),
    path("contact/", views.ContactView.as_view()),
]
