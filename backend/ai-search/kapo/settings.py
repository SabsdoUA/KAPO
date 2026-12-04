import os

from kapo_support.service import service_settings

globals().update(service_settings("ai_search", os.environ))
MARKETPLACE_AI_KEY = os.environ.get("MARKETPLACE_AI_KEY", "")
KAPO_TEST_FIXTURES = os.environ.get("KAPO_TEST_FIXTURES") == "1"
AI_MODEL = os.environ.get("AI_MODEL", "fake")
AI_SEARCH_GATEWAY_KEY = os.environ.get("AI_SEARCH_GATEWAY_KEY", "")
AI_SEARCH_MARKETPLACE_HOST = os.environ.get("AI_SEARCH_MARKETPLACE_HOST", "marketplace")
AI_SEARCH_MARKETPLACE_PORT = int(os.environ.get("AI_SEARCH_MARKETPLACE_PORT", "8000"))
AI_SEARCH_GUEST_TURNS = int(os.environ.get("GUEST_AI_SUCCESS_LIMIT", "10"))
AI_SEARCH_ACCOUNT_TURNS = int(os.environ.get("ACCOUNT_AI_SUCCESS_LIMIT", "100"))
AI_SEARCH_NETWORK_ATTEMPTS = int(os.environ.get("GUEST_AI_IP_ATTEMPTS_PER_HOUR", "30"))
AI_SEARCH_OLLAMA_URL = os.environ.get("AI_SEARCH_OLLAMA_URL", "http://localhost:11434")
AI_SEARCH_OLLAMA_MODEL = os.environ.get("AI_SEARCH_OLLAMA_MODEL", "")
AI_SEARCH_INTERPRET_TIMEOUT = max(
    1, min(15, int(os.environ.get("AI_SEARCH_INTERPRET_TIMEOUT", "8")))
)
# The local model judges candidates for conversational requests within this budget; the
# gateway allows a search turn 115 seconds.
AI_SEARCH_JUDGE_TIMEOUT = max(5, min(90, int(os.environ.get("AI_SEARCH_JUDGE_TIMEOUT", "85"))))
AI_SEARCH_ASSISTANT_MODEL = os.environ.get("AI_SEARCH_ASSISTANT_MODEL", "")
AI_SEARCH_EMBEDDING_MODEL = os.environ.get("AI_SEARCH_EMBEDDING_MODEL", "")
AI_SEARCH_VISION_MODEL = os.environ.get("AI_SEARCH_VISION_MODEL", "")
AI_SEARCH_VISION_MODE = os.environ.get("AI_SEARCH_VISION_MODE", "structured")
AI_SEARCH_LISTING_MODEL = os.environ.get("AI_SEARCH_LISTING_MODEL", "")
AI_SEARCH_IDENTITY_KEY = os.environ.get("AI_SEARCH_IDENTITY_KEY", "")
AI_SEARCH_NOTIFICATIONS_KEY = os.environ.get("AI_SEARCH_NOTIFICATIONS_KEY", "")
