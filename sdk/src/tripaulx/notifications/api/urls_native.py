"""Native route, mounted at ``api/native/v1/notifications/`` (workspaces).

404 while ``NATIVE_API_ENABLED`` is off. The list, the badge and the
preferences have no native twin: the bearer works on ``api/v1/notifications/``.
"""

from django.urls import path

from .views import NativePushDeviceView

app_name = "tpsdk_notifications_native"

urlpatterns = [path("device/", NativePushDeviceView.as_view(), name="device")]
