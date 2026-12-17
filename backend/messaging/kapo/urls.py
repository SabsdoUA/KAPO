from django.urls import path
from kapo_support.service import readiness

from . import api

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/conversations/<uuid:conversation_id>/assist", api.check_assistance),
    path("api/v1/conversations", api.conversations),
    path("api/v1/conversations/system/messages", api.system_messages),
    path("api/v1/conversations/system/read", api.system_read),
    path("api/v1/conversations/<uuid:conversation_id>/messages", api.messages),
    path("api/v1/conversations/<uuid:conversation_id>/read", api.read),
    path("api/v1/conversations/<uuid:conversation_id>/preferences", api.preferences),
    path("api/v1/conversations/<uuid:conversation_id>/attachments", api.upload),
    path(
        "api/v1/conversations/<uuid:conversation_id>/attachments/<uuid:attachment_id>",
        api.attachment,
    ),
    path("internal/v1/messaging/system-messages", api.system_message),
    path("internal/v1/messaging/system-inbox", api.system_inbox),
    path("internal/v1/messaging/pickup-candidates", api.pickup_candidates),
]
