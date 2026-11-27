"""Read public reputation from its owning service over a signed internal request."""

import json
from http.client import HTTPConnection, HTTPException

from django.conf import settings
from kapo_support.auth import sign_context
from kapo_support.http import ApiProblem


def reputation_for(user_id):
    unavailable = ApiProblem(
        503, "REPUTATION_UNAVAILABLE", "Profile information is unavailable.", retryable=True
    )
    key = getattr(settings, "IDENTITY_MARKETPLACE_REPUTATION_KEY", "")
    if len(key) < 32:
        raise unavailable
    connection = HTTPConnection("marketplace", 8000, timeout=3)
    try:
        token = sign_context(key=key, issuer="identity", audience="marketplace")
        connection.request(
            "GET", f"/internal/v1/reputation/{user_id}", headers={"X-Kapo-Context": token}
        )
        response = connection.getresponse()
        if response.status != 200:
            raise unavailable
        body = json.loads(response.read(4097))
        if not isinstance(body, dict) or any(
            type(body.get(field)) is not int or body[field] < 0
            for field in ("review_count", "completed_sales")
        ):
            raise unavailable
        result = {field: body[field] for field in ("review_count", "completed_sales")}
        average = body.get("average_rating")
        if average is not None and (type(average) not in {float, int} or not 1 <= average <= 5):
            raise unavailable
        return {**result, "average_rating": average}
    except (OSError, HTTPException, ValueError) as error:
        raise unavailable from error
    finally:
        connection.close()
