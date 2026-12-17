from django.urls import path
from kapo_support.service import readiness

from .history_api import history
from .listing_api import listing_assistance
from .monitor_api import match_eligibility, saved_searches
from .search_api import search_api, search_models

urlpatterns = [
    path("health/ready", readiness),
    path("internal/v1/ai/listing-assistance", listing_assistance),
    path(
        "api/v1/conversations/<uuid:session_id>/assist", search_api, {"action": "seller_question"}
    ),
    path("api/v1/search/models", search_models),
    path("api/v1/search/sessions", search_api, {"action": "session"}),
    path("api/v1/search/sessions/<uuid:session_id>/turns", search_api, {"action": "turn"}),
    path("api/v1/search/sessions/<uuid:session_id>/review", search_api, {"action": "review"}),
    path("api/v1/search/comparisons", search_api, {"action": "comparison"}),
    path("api/v1/search/history", history),
    path("api/v1/search/history/<uuid:session_id>", history),
    path("api/v1/saved-searches", saved_searches),
    path("api/v1/saved-searches/<uuid:monitor_id>", saved_searches),
    path("internal/v1/ai/match-eligibility", match_eligibility),
]
