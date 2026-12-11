from django.urls import path
from kapo_support.service import readiness

from .api import cases
from .api.messages import message_assessment

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/moderation/cases/<uuid:case_id>", cases.case_resource),
    path("api/v1/ops/moderation/cases", cases.review_queue),
    path("api/v1/ops/moderation/cases/<uuid:case_id>/decisions", cases.review_decision),
    path("internal/v1/moderation/messages", message_assessment),
]
