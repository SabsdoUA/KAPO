"""Stateless Slovak translation for buyer-reviewed messages."""

import re
from collections import Counter

from django.conf import settings
from kapo_support.http import ApiProblem

from .providers.ollama import Ollama


def _terms(text):
    return Counter(re.findall(r"\d+(?:[.,]\d+)?|[%€$£]", text))


def seller_question(request, *, previous="", recent=(), language="sk"):
    if (
        not isinstance(previous, str)
        or len(previous) > 4000
        or not isinstance(recent, (list, tuple))
        or len(recent) > 4
        or any(
            not isinstance(row, dict)
            or set(row) != {"mine", "text"}
            or type(row["mine"]) is not bool
            or not isinstance(row["text"], str)
            or len(row["text"]) > 1000
            for row in recent
        )
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the draft context.")
    if not isinstance(request, str) or not request.strip() or len(request) > 1500:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a short request.")
    try:
        model = Ollama(
            settings.AI_SEARCH_OLLAMA_URL, settings.AI_SEARCH_ASSISTANT_MODEL, timeout=90
        )
        result = model.seller_question(
            request.strip(), previous=previous, recent=recent, language=language
        )
    except ValueError:
        result = None
    if not isinstance(result, str):
        raise ApiProblem(503, "MODEL_UNAVAILABLE", "Translation unavailable.", retryable=True)
    question = result.strip()
    if (
        not question.endswith(("?", ".", "!"))
        or re.match(r"^(hello|hi|hey|dobrý deň|ahoj|zdravím)\b", question, re.I)
        or len(question) > 2500
        or re.search(r"[\u0400-\u052f]", question)
        or not _terms(request) <= _terms(question)
        or not _terms(question) <= _terms(request) + _terms(previous)
    ):
        raise ApiProblem(422, "CHECK_TRANSLATION", "Review the request and try again.")
    return question
