"""Public catalog and owned search-session wire contracts."""

import pytest
from test_identity import ID, PUBLIC, command, operation, reply, validator

SESSIONS = "/search/sessions"
TURNS = f"{SESSIONS}/{{id}}/turns"
COMPARISONS = "/search/comparisons"
OTHER_ID = "a456e6a0-74b4-4b4b-bdaa-3b393780167f"
RESET = "2026-11-22T18:00:00Z"


@pytest.mark.parametrize(
    "path,method,status,schema,security",
    [
        ("/categories", "get", 200, "CategoryPage", [{}]),
        ("/listings", "get", 200, "ListingSummaryPage", [{}]),
        ("/listings/{id}", "get", 200, "ListingDetail", [{}]),
        ("/favorites", "get", 200, "FavoritePage", [{"session": []}]),
        (
            "/favorites/{listing_id}",
            "put",
            200,
            "Favorite",
            [{"session": [], "csrf": []}],
        ),
        ("/favorites/{listing_id}", "delete", 204, None, [{"session": [], "csrf": []}]),
    ],
)
def test_catalog_and_favorite_operations(path, method, status, schema, security):
    op = operation(path, method)
    assert op["security"] == security
    if schema:
        assert reply(op, status).schema["$ref"] == f"#/components/schemas/{schema}"
    else:
        assert "content" not in op["responses"][str(status)]
    if path.startswith("/favorites"):
        assert {"401", "403"} <= op["responses"].keys()
        assert op["responses"][str(status)]["headers"]["Cache-Control"]["schema"] == {
            "const": "no-store"
        }
        assert all(
            parameter.get("name") not in {"user_id", "owner_id"} for parameter in op["parameters"]
        )
    if path == "/listings":
        fields = {parameter["name"]: parameter["schema"] for parameter in op["parameters"]}
        assert {"category", "q", "sort", "cursor", "limit"} <= fields.keys()
        assert set(fields["sort"]["enum"]) == {"relevance", "newest", "views", "for_you"}


def test_session_creation_and_turn_require_server_owned_actor_context():
    create = operation(SESSIONS, "post")
    turn = operation(TURNS, "post")
    actors = [{"guest": [], "csrf": []}, {"session": [], "csrf": []}]
    assert turn["security"] == actors
    assert create["security"] == [*actors, {"csrf": []}]
    assert turn["x-actor"] == "Search session owner"
    assert {"401", "403", "404", "412", "428"} <= turn["responses"].keys()
    assert {"$ref": "#/components/parameters/IfMatch"} in turn["parameters"]
    assert PUBLIC["components"]["securitySchemes"]["guest"]["in"] == "cookie"

    for op, payload in [(create, {"locale": "sk"}), (turn, {"message": "Len modré."})]:
        request = command(op)
        request.validate(payload)
        for actor_field in ("owner_user_id", "guest_session_hash", "guest_id"):
            assert not request.is_valid({**payload, actor_field: ID})
    reply(create, 201).validate(
        {"session_id": ID, "version": 0, "usage": {"remaining": 5, "reset_at": RESET}}
    )


def test_exhausted_guest_quota_uses_429_with_reset_and_sign_in_action():
    quota = reply(operation(TURNS, "post"), 429)
    body = {
        "code": "GUEST_AI_LIMIT_REACHED",
        "message": "Guest AI allowance exhausted.",
        "correlation_id": ID,
        "retryable": False,
        "remaining": 0,
        "reset_at": RESET,
        "action": {"type": "sign_in"},
    }
    quota.validate(body)
    for patch in ({"code": "RATE_LIMITED"}, {"remaining": 1}, {"reset_at": "tomorrow"}):
        assert not quota.is_valid({**body, **patch})
    assert not quota.is_valid({key: value for key, value in body.items() if key != "action"})


def test_photo_turn_accepts_images_without_text_on_the_same_owned_endpoint():
    operation_schema = operation(TURNS, "post")
    body = operation_schema["requestBody"]["content"]["multipart/form-data"]["schema"]
    schema = validator(body)
    schema.validate({"images": ["bytes"]})
    schema.validate({"images": ["bytes"], "message": "Used, up to €35"})
    assert not schema.is_valid({"images": []})
    assert not schema.is_valid({"images": ["bytes"] * 4})
    assert not schema.is_valid({"images": ["bytes"], "owner_user_id": ID})
    assert "413" in operation_schema["responses"]


def test_search_results_distinguish_exact_matches_and_explain_alternatives():
    schema = reply(operation(TURNS, "post"), 200)
    listing = {
        "id": ID,
        "revision_id": OTHER_ID,
        "version": 1,
        "title": "Blue bicycle",
        "price": {"currency": "EUR", "amount_cents": 15000},
        "condition": "used",
        "location": "Bratislava",
        "image_url": "/images/bike.webp",
        "seller": {"id": OTHER_ID, "display_name": "Seller"},
        "review_pending": False,
        "purchase_eligible": True,
        "fulfillment_options": ["pickup"],
    }
    alternative = {
        "listing": {**listing, "id": OTHER_ID, "price": {"currency": "EUR", "amount_cents": 18000}},
        "unmet_constraints": ["max_cents"],
    }
    result = {
        "session_id": ID,
        "version": 1,
        "criteria": {
            "max_cents": 15000,
            "condition": ["used"],
            "fulfillment": ["pickup"],
            "attributes": {},
            "sort": "relevance",
        },
        "exact_matches": [listing],
        "alternatives": [alternative],
        "usage": {"remaining": 4, "reset_at": RESET},
    }
    schema.validate(result)
    assert not schema.is_valid({**result, "exact_matches": [alternative]})
    assert not schema.is_valid({**result, "alternatives": [listing]})
    unexplained = {**alternative, "unmet_constraints": []}
    assert not schema.is_valid({**result, "alternatives": [unexplained]})
    schema.validate(
        {
            **result,
            "visual_search": True,
            "alternatives": [],
            "similar_matches": [alternative["listing"]],
            "catalog_preview_similar": [{**listing, "purchase_eligible": False}],
        }
    )


def test_comparisons_are_bounded_and_include_unknown_facts():
    op = operation(COMPARISONS, "post")
    request = command(op)
    request.validate({"listing_ids": [ID, OTHER_ID], "session_id": ID})
    for ids in ([], [ID, ID], list(f"930257f3-1ffe-4c71-a64b-{n:012x}" for n in range(5))):
        assert not request.is_valid({"listing_ids": ids})
    assert not request.is_valid({"listing_ids": [ID], "owner_user_id": OTHER_ID})
    response = reply(op, 200)
    response.validate(
        {"items": [{"listing_id": ID, "facts": {"condition": "used"}, "unknown_fields": ["color"]}]}
    )
    assert not response.is_valid({"items": [{"listing_id": ID, "facts": {}}]})
    assert "404" in op["responses"]
    validator(PUBLIC["components"]["schemas"]["Comparison"]).validate(
        {"listing_id": ID, "facts": {}, "unknown_fields": ["shipping"]}
    )


def test_deferred_review_replaces_indexed_results_without_a_new_version():
    turn = operation(TURNS, "post")
    review = operation(f"{SESSIONS}/{{id}}/review", "post")
    assert review["security"] == turn["security"]
    assert review["x-actor"] == "Search session owner"
    assert {"$ref": "#/components/parameters/IfMatch"} in review["parameters"]
    assert {"401", "403", "404", "409", "412", "428", "503"} <= review["responses"].keys()
    assert "requestBody" not in review
    command(turn).validate({"message": "darček pre otca", "defer_review": True})
    assert not command(turn).is_valid({"message": "darček", "defer_review": "yes"})
    schema = reply(review, 200).schema
    assert schema["$ref"] == "#/components/schemas/SearchResult"
    properties = PUBLIC["components"]["schemas"]["SearchResult"]["properties"]
    assert properties["model_review_pending"]["type"] == "boolean"
