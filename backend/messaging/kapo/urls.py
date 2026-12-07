from django.urls import path
from kapo_support.service import readiness

from . import api

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/conversations", api.conversations),
    path("api/v1/conversations/<uuid:conversation_id>/messages", api.messages),
    path("api/v1/conversations/<uuid:conversation_id>/read", api.read),
    path("internal/v1/messaging/system-messages", api.system_message),
]
