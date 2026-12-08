from django.urls import path
from kapo_support.service import readiness

from .api import notification_api

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/notifications", notification_api),
    path("api/v1/notifications/<uuid:notice_id>/read", notification_api),
    path("api/v1/me/notification-preferences", notification_api, {"preferences": True}),
]
