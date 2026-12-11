"""Synchronous chat-message moderation for Messaging, under the same prohibited-item rules
as listings. Messaging delivers a message only after an "allowed" answer here."""

import json
import logging

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.adapters import Outcome
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller

from ..automation import RULE_VERSION
from ..ollama import OllamaModeration

LOGGER = logging.getLogger(__name__)
TEXT_LIMIT = 4000
# Messaging waits for this answer while the sender sees "sending"; a busy CPU host answers
# later than this, and the message is then reported as not checked, never delivered.
MODEL_TIMEOUT = 8


@csrf_exempt
def message_assessment(request):
    try:
        context = caller(
            request,
            key=getattr(settings, "MESSAGING_MODERATION_KEY", ""),
            issuer="messaging",
            audience="moderation",
        )
        if context.actor is not None or request.method != "POST":
            raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Messaging service identity.")
        try:
            body = json.loads(request.body)
            text = body["text"]
            if set(body) != {"text"} or not isinstance(text, str) or not text.strip():
                raise ValueError
            if len(text) > TEXT_LIMIT:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ApiProblem(422, "INVALID_FIELDS", "Provide the message text.") from None
        try:
            provider = OllamaModeration(
                settings.MODERATION_OLLAMA_URL,
                settings.MODERATION_OLLAMA_MODEL,
                timeout=MODEL_TIMEOUT,
            )
            result = provider.moderate_message(text)
        except ValueError:
            # No local moderation model is configured.
            result = None
        if result is None or result.outcome != Outcome.SUCCEEDED:
            LOGGER.warning(
                "message_moderation_unavailable reason=%s",
                "NOT_CONFIGURED" if result is None else result.error_code,
            )
            raise ApiProblem(
                503, "MODERATION_UNAVAILABLE", "The message could not be checked.", retryable=True
            )
        value = result.value
        LOGGER.warning(
            "message_moderation outcome=%s source=%s violations=%s",
            value["outcome"],
            value["source"],
            ",".join(value["violations"]),
        )
        response = JsonResponse(
            {
                "outcome": value["outcome"],
                "violations": value["violations"],
                "rule_version": RULE_VERSION,
            }
        )
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response
