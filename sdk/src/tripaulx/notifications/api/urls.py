"""Routes of the notification center, mounted at ``api/v1/notifications/``."""

from django.urls import path

from .views import NotificationListView, PreferencesView, ReadView, UnreadView

app_name = "tpsdk_notifications"

urlpatterns = [
    path("", NotificationListView.as_view(), name="list"),
    path("unread/", UnreadView.as_view(), name="unread"),
    path("read/", ReadView.as_view(), name="read"),
    path("preferences/", PreferencesView.as_view(), name="preferences"),
]
