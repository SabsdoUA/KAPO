import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from kapo_support.http import (
    ApiProblem,
    CursorCodec,
    cursor_page,
    idempotency_conflict,
    page_limit,
    require_version,
)
from kapo_support.observability import CorrelationMiddleware


@pytest.mark.parametrize(
    "value,status,code",
    [
        (None, 428, "PRECONDITION_REQUIRED"),
        ('"3"', 412, "STALE_VERSION"),
        ("*", 400, "INVALID_VERSION"),
        ('W/"4"', 400, "INVALID_VERSION"),
    ],
)
def test_version_contract(value, status, code):
    with pytest.raises(ApiProblem) as caught:
        require_version(value, 4)
    response = caught.value.response()
    body = json.loads(response.content)
    assert response.status_code == status
    assert body["code"] == code
    assert body.get("current_version") == (4 if status == 412 else None)
    require_version('"4"', 4)


def test_conflict_correlates_without_logging_request_data(caplog):
    credential = "sensitive-unstructured-test-input"
    request_id = str(uuid4())
    request = SimpleNamespace(
        method="POST",
        META={"HTTP_X_CORRELATION_ID": request_id, "HTTP_AUTHORIZATION": credential},
        body=credential,
    )
    with caplog.at_level("INFO", logger="kapo.http"):
        response = CorrelationMiddleware(lambda _: idempotency_conflict().response())(request)
    body = json.loads(response.content)
    assert response.status_code == 409
    assert body["code"] == "IDEMPOTENCY_CONFLICT"
    assert body["correlation_id"] == response["X-Correlation-ID"] == request_id
    assert response["Cache-Control"] == "no-store"
    record = caplog.records[0]
    assert record.correlation_id == request_id
    assert credential not in str(record.__dict__)


def test_cursor_is_bound_to_visibility_and_query():
    key = "test-signing-key-private-to-the-owning-service"
    cursor = CursorCodec(key, "listings:newest:owner-one")
    page = cursor_page(["a", "b", "c"], limit=2, cursor=cursor, position=str)
    assert page["items"] == ["a", "b"]
    assert cursor.decode(page["next_cursor"]) == "b"
    assert cursor_page(["c"], limit=2, cursor=cursor, position=str)["next_cursor"] is None
    with pytest.raises(ApiProblem):
        CursorCodec(key, "listings:newest:owner-two").decode(page["next_cursor"])
    with pytest.raises(ApiProblem):
        cursor.decode(page["next_cursor"] + "changed")
    assert page_limit(None) == 24
    assert page_limit("100") == 100
    with pytest.raises(ApiProblem):
        page_limit("101")
