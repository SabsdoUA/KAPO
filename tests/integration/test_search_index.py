"""Run the versioned index and exact ranking against local PostgreSQL/pgvector."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

PROBE = """
import os
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid4, uuid5

import django
from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone
from kapo_support.adapters import Outcome, ProviderResult
from kapo_support.http import ApiProblem
from psycopg import sql

settings.configure(
    SECRET_KEY="search-index-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {
        "ENGINE": "django.db.backends.postgresql", "HOST": "postgres",
        "NAME": "ai_search_db", "USER": "kapo_admin",
        "PASSWORD": os.environ["POSTGRES_ADMIN_PASSWORD"],
    }},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField", USE_TZ=True,
)
django.setup()
from kapo.indexing import ListingSnapshot, SnapshotConflict, index_event, reconcile, store_embedding
from kapo.conversations import compare_listings, refine
from kapo.limits import (
    QuotaPolicy, guest_identity, issue_guest_cookie, reconcile_abandoned, reserve, settle,
)
from kapo.models import (
    GuestUsage, ListingEmbedding, RecommendationSignal, SearchCriteria, SearchSession,
)
from kapo.models.usage import ModelBudget
from kapo.providers.ollama import Ollama
from kapo.recommendations import apply_consent_event, recommend, record_signal
from kapo.search import exact_listings, near_matches
from kapo.site_assistant import wants_answer
from kapo.visual_search import _observe, visual_matches


def rejects(action, constraint):
    try:
        with transaction.atomic():
            action()
    except IntegrityError as error:
        assert constraint in str(error), error
    else:
        raise AssertionError(constraint)


with transaction.atomic():
    schema = sql.Identifier("kapo_search_test_" + uuid4().hex)
    with connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        cursor.execute(sql.SQL("CREATE SCHEMA {} AUTHORIZATION ai_search").format(schema))
        cursor.execute("SET LOCAL ROLE ai_search")
        cursor.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
    MigrationRecorder(connection).ensure_schema()
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(schema))
    call_command("migrate", verbosity=0)
    call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

    now = timezone.now()
    future = now + timedelta(days=1)
    quota = {"guest_hash": "a" * 64, "window_start": now, "expires_at": future}
    GuestUsage.objects.create(**quota)
    rejects(lambda: GuestUsage.objects.create(**quota), "search_guest_one_window")
    rejects(lambda: GuestUsage.objects.create(**(quota | {"guest_hash": ""})),
            "search_guest_nonempty_hash")
    signal = {"user_id": uuid4(), "source_ref": uuid4(), "source_kind": "conversation",
              "derived_at": now, "expires_at": future}
    rejects(lambda: RecommendationSignal.objects.create(**signal),
            "search_signal_conversation_consent")
    RecommendationSignal.objects.create(**signal, consent_version=1)

    key = "independent-guest-cookie-and-bucket-key"
    cookie = issue_guest_cookie(key)
    guest = guest_identity(cookie, key)
    assert guest_identity(cookie, key) == guest and len(guest) == 64
    try:
        guest_identity(cookie + "tampered", key)
    except ApiProblem as error:
        assert error.status == 401
    else:
        raise AssertionError("Tampered guest identity passed verification")

    def limited(expected, **kwargs):
        try:
            reserve(**kwargs)
        except ApiProblem as error:
            assert error.body["code"] == expected
            return error
        raise AssertionError("Quota limit was not enforced")

    policy = QuotaPolicy(daily_budget_micros=100)
    usage = dict(policy=policy, network_ip="192.0.2.1", key=key,
                 cost_ceiling_micros=2, guest_hash=guest, now=now)
    reservations = [reserve(**usage) for _ in range(10)]
    exhausted = limited("GUEST_AI_LIMIT_REACHED", **usage)
    assert exhausted.status == 429 and exhausted.body["action"] == {"type": "sign_in"}
    assert settle(reservations.pop(), succeeded=False, actual_cost_micros=None)
    replacement = reserve(**usage)
    assert settle(replacement, succeeded=True, actual_cost_micros=1)
    assert not settle(replacement, succeeded=True, actual_cost_micros=1)
    for reservation in reservations:
        assert settle(reservation, succeeded=True, actual_cost_micros=1)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    saved = GuestUsage.objects.get(guest_hash=guest, window_start=day)
    assert (saved.successful_turns, saved.pending_slots) == (10, 0)
    assert ModelBudget.objects.get(pk=day).charged_micros == 12
    limited("GUEST_AI_LIMIT_REACHED", **usage)
    reserve(**(usage | {"now": now + timedelta(days=1)}))

    limited("AI_BUDGET_UNAVAILABLE", **(usage | {
        "guest_hash": guest_identity(issue_guest_cookie(key), key),
        "policy": QuotaPolicy(daily_budget_micros=12),
    }))
    account = {
        **usage, "guest_hash": None, "user_id": uuid4(),
        "policy": QuotaPolicy(daily_budget_micros=100, account_turns=1),
    }
    assert settle(reserve(**account), succeeded=True, actual_cost_micros=1)
    limited("AI_LIMIT_REACHED", **account)
    network = {
        **usage, "network_ip": "192.0.2.2", "policy": QuotaPolicy(100, network_attempts=1),
        "guest_hash": guest_identity(issue_guest_cookie(key), key),
    }
    assert settle(reserve(**network), succeeded=False, actual_cost_micros=0)
    limited("AI_RATE_LIMITED", **(network | {
        "network_ip": "::ffff:192.0.2.2",
        "guest_hash": guest_identity(issue_guest_cookie(key), key),
    }))

    old = now - timedelta(days=2)
    recovered_guest = guest_identity(issue_guest_cookie(key), key)
    expired_slot = reserve(**(usage | {"guest_hash": recovered_guest, "now": old}))
    assert reconcile_abandoned() == 1
    assert reconcile_abandoned() == 0
    assert not settle(expired_slot, succeeded=True, actual_cost_micros=0)
    ledger = GuestUsage.objects.get(guest_hash=recovered_guest)
    assert (ledger.successful_turns, ledger.pending_slots) == (0, 0)
    assert ModelBudget.objects.get(pk=ledger.window_start).charged_micros == 2

    category = uuid4()
    blue = ListingSnapshot(uuid4(), 2, uuid4(), category, title="Trek bicycle",
                           price_cents=15000, condition="used", brand="Trek", color="Blue",
                           pickup=True, geography="Žilina", verified_attributes={"frame": "M"},
                           eligible=True)
    second = replace(blue, listing_id=uuid4(), approved_revision_id=uuid4(),
                     title="Trek road bicycle", price_cents=14000)
    near = replace(blue, listing_id=uuid4(), approved_revision_id=uuid4(), price_cents=15001)
    missing_fact = replace(blue, listing_id=uuid4(), approved_revision_id=uuid4(),
                           verified_attributes={})
    event = {"type": "listing.published", "producer": "Marketplace",
             "aggregate_id": str(blue.listing_id), "aggregate_version": 2}
    assert index_event(event, lambda listing_id: blue)
    def unexpected_load(listing_id):
        raise AssertionError("A duplicate event fetched Marketplace")
    assert not index_event(event, unexpected_load)
    assert reconcile([second, near, missing_fact, blue]) == 3
    assert reconcile([blue, second, near, missing_fact]) == 0
    assert reconcile([replace(blue, source_version=1, color="red")]) == 0
    try:
        reconcile([replace(blue, color="red")])
    except SnapshotConflict:
        pass
    else:
        raise AssertionError("Accepted changed facts for the same source version")

    assert store_embedding(blue.listing_id, blue.approved_revision_id, "demo-v1", [1, 2])
    assert store_embedding(second.listing_id, second.approved_revision_id, "demo-v1", [0, 0])
    assert store_embedding(near.listing_id, near.approved_revision_id, "demo-v1", [1, 2])
    assert store_embedding(missing_fact.listing_id, missing_fact.approved_revision_id,
                           "demo-v1", [1, 2])
    criteria = SearchCriteria(category=category, price_max_cents=15000, condition_set=["used"],
                              brand="TREK", color="BLUE", pickup=True, geography="Žilina",
                              validated_attributes={"frame": "M"})

    def ranked(**kwargs):
        return list(exact_listings(criteria, **kwargs).values_list("listing_id", flat=True))

    assert ranked() == sorted([blue.listing_id, second.listing_id])
    assert ranked(text="road")[0] == second.listing_id
    assert ranked(model_version="demo-v1", vector=[1, 2]) == [blue.listing_id, second.listing_id]
    assert ranked(model_version="demo-v2", vector=[1, 2]) == ranked()
    assert ranked(model_version="demo-v1", vector=[1, 2, 3]) == ranked()
    alternative_scope = [near.listing_id, missing_fact.listing_id]
    assert not exact_listings(criteria, listing_ids=alternative_scope).exists()
    alternatives = dict(near_matches(criteria, text="Trek bicycle", listing_ids=alternative_scope))
    assert alternatives == {
        near.listing_id: ["max_cents"],
        missing_fact.listing_id: ["attributes.frame (unknown)"],
    }
    assert near_matches(criteria, text="Trek bicycle", listing_ids=[uuid4()]) == []

    visual_category = uuid4()
    model_match = replace(blue, listing_id=uuid4(), approved_revision_id=uuid4(),
                          category=visual_category, title="Trek Domane bicycle", price_cents=12000)
    similar_match = replace(second, listing_id=uuid4(), approved_revision_id=uuid4(),
                            category=visual_category)
    expensive_match = replace(near, listing_id=uuid4(), approved_revision_id=uuid4(),
                              category=visual_category)
    reconcile([model_match, similar_match, expensive_match])
    observed = {
        "product": "bicycle", "local_product": "bicykel", "brand": "Trek",
        "model": "Domane", "features": "blue road", "required_terms": ["trek"],
    }
    visual_scope = [model_match.listing_id, similar_match.listing_id, expensive_match.listing_id]
    visual_criteria = SearchCriteria(category=visual_category, price_max_cents=15000)
    exact_photo, similar_photo = visual_matches(
        visual_criteria, observed, text="bicycle", vector=None, model_version="",
        listing_ids=visual_scope,
    )
    assert exact_photo == (model_match.listing_id,)
    assert similar_photo == ((similar_match.listing_id, []),)

    class UnusedTextModel:
        def interpret_search(self, *args):
            raise AssertionError("A clear photo refinement called the text model")

    photo_session = SearchSession.objects.create(
        guest_session_hash=guest, locale="en", expires_at=future,
    )
    photo_request = dict(
        user_id=None, guest_hash=guest, model=UnusedTextModel(),
        category_rules=lambda _: {},
        categories={str(visual_category): {"labels": {"en": "Bicycles", "sk": "Bicykle"}}},
        inventory_ids=visual_scope,
    )
    photo_facts = {**observed, "category": str(visual_category)}
    for question in (
        "Where can I find something similar to this photo?",
        "Де знайти щось схоже на це?",
    ):
        assert not wants_answer(question, photo_context=True)
    assert wants_answer("Describe this photo.", photo_context=True)
    first_photo_turn = refine(
        photo_session.pk,
        if_match="0",
        message="Where can I find something similar to this photo, Trek up to €1?",
        visual_facts=photo_facts,
        **photo_request,
    )
    assert first_photo_turn.visual_search and first_photo_turn.query == "bicycle"
    assert first_photo_turn.criteria.brand.lower() == "trek"
    assert first_photo_turn.criteria.price_max_cents == 100
    assert not first_photo_turn.exact_listing_ids and not first_photo_turn.alternatives
    raised_budget = refine(
        photo_session.pk, if_match=str(first_photo_turn.version),
        message="up to €150", **photo_request,
    )
    assert raised_budget.visual_search and raised_budget.query == first_photo_turn.query
    assert raised_budget.criteria.brand == first_photo_turn.criteria.brand
    assert raised_budget.exact_listing_ids == (model_match.listing_id,)

    with (
        patch("kapo.providers.ollama.SLOTS") as slots,
        patch("kapo.providers.ollama.HTTPConnection") as connect,
    ):
        client = Ollama("http://ollama:11434", "fixture-vision")
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"done_reason":"stop","message":{"content":"A bicycle"}}'
        assert _observe(client, ["fixture-image"], "What is shown?", limit=36) == "A bicycle"
        slots.acquire.assert_called_once_with(timeout=30)
        slots.release.assert_called_once_with()

    event.update(aggregate_version=3, type="listing.revision_pending")
    assert index_event(event, lambda listing_id: replace(blue, source_version=3))
    assert ListingEmbedding.objects.filter(listing_id=blue.listing_id).exists()
    assert ranked() == sorted([blue.listing_id, second.listing_id])
    next_revision = replace(blue, source_version=4, approved_revision_id=uuid4(), color="green")
    event.update(aggregate_version=4, type="listing.published")
    assert index_event(event, lambda listing_id: next_revision)
    assert not ListingEmbedding.objects.filter(listing_id=blue.listing_id).exists()
    assert not store_embedding(blue.listing_id, blue.approved_revision_id, "demo-v1", [1, 2])
    assert ranked() == [second.listing_id]
    tombstone = ListingSnapshot(second.listing_id, 3)
    assert reconcile([tombstone, second]) == 1
    assert ranked() == []

    if os.environ.get("KAPO_TEST_OLLAMA") == "1":
        provider = Ollama("http://ollama:11434", "bge-m3", timeout=30)
        semantic_category = uuid4()
        bicycle = ListingSnapshot(uuid4(), 1, uuid4(), semantic_category, title="Child's bicycle",
                                  price_cents=9000, condition="used", eligible=True)
        variants = [
            bicycle,
            replace(bicycle, listing_id=uuid4(), approved_revision_id=uuid4(),
                    price_cents=15000),
            replace(bicycle, listing_id=uuid4(), approved_revision_id=uuid4(),
                    title="Solid oak dining table"),
        ]
        reconcile(variants)
        for item in variants:
            embedded = provider.embed(item.title, "bge-m3")
            assert embedded is not None and len(embedded) == 1024
            assert store_embedding(item.listing_id, item.approved_revision_id, "bge-m3", embedded)
        query = "detský bicykel"
        query_vector = provider.embed(query, "bge-m3")
        assert query_vector is not None
        filters = SearchCriteria(category=semantic_category, price_max_cents=10000)
        scope = [item.listing_id for item in variants]
        assert not exact_listings(
            filters, text=query, listing_ids=scope,
        ).exists()
        semantic = exact_listings(
            filters, text=query, listing_ids=scope,
            vector=query_vector, model_version="bge-m3",
        )
        assert list(semantic.values_list("listing_id", flat=True)) == [bicycle.listing_id]

    import json
    from pathlib import Path
    fixture = json.loads(Path("/fixtures/search_cases.json").read_text(encoding="utf-8"))
    untrusted_text = {
        turn["untrusted_listing"]["listing_id"]: turn["untrusted_listing"]["description"]
        for turn in fixture["multi_turn"] if "untrusted_listing" in turn
    }

    def fixture_id(label):
        return uuid5(NAMESPACE_URL, "kapo-search-fixture/" + label)

    def project(item):
        return ListingSnapshot(
            listing_id=fixture_id(item["id"]), source_version=item["approved_revision"],
            approved_revision_id=fixture_id(item["id"] + "/approved"),
            category=fixture_id(item["category"]), title=item["id"],
            description=untrusted_text.get(item["id"], ""),
            price_cents=item["price_cents"], condition=item["condition"], color=item["color"] or "",
            brand=item["brand"] or "", geography=item["geography"],
            shipping=item["fulfillment"] == "shipping", pickup=item["fulfillment"] == "pickup",
            verified_attributes=item["attributes"], eligible=item["eligible"],
        )

    def translate(criteria):
        fields = {
            "min_cents": "price_min_cents", "max_cents": "price_max_cents",
            "condition": "condition_set", "attributes": "validated_attributes",
        }
        patch = {fields.get(key, key): value for key, value in criteria.items()}
        if "category" in patch:
            patch["category"] = str(fixture_id(patch["category"]))
        if "condition_set" in patch:
            patch["condition_set"] = [patch["condition_set"]]
        if "fulfillment" in patch:
            mode = patch.pop("fulfillment")
            patch.update(shipping=mode == "shipping", pickup=mode == "pickup")
        return patch

    class Model:
        def __init__(self, patch=None, *, outcome=Outcome.SUCCEEDED):
            self.patch = patch or {}
            self.outcome = outcome
            self.calls = []

        def interpret_search(self, message, prior_criteria, locale):
            self.calls.append((message, prior_criteria, locale))
            return ProviderResult(self.outcome, now, value={"patch": self.patch})

    categories = {
        fixture_id(category): {name: {"type": kind} for name, kind in attributes.items()}
        for category, attributes in {
            "bike": {"frame": "string"}, "chair": {"material": "string"},
            "phone": {"storage_gb": "integer"}, "camera": {"megapixels": "integer"},
        }.items()
    }
    assert reconcile(map(project, fixture["catalog"])) == len(fixture["catalog"])
    owner = uuid4()
    sessions = {}
    for case in fixture["searches"]:
        session = SearchSession.objects.create(owner_user_id=owner, locale=case["locale"],
                                               expires_at=future)
        sessions[case["id"]] = session.pk
        result = refine(session.pk, user_id=owner, guest_hash=None, if_match="0",
                        message=case["message"], model=Model(translate(case["criteria"])),
                        category_rules=categories.get)
        assert not result.clarification, case["id"]
        expected = {fixture_id(key) for key in case["exact"]}
        assert set(result.exact_listing_ids) == expected, case["id"]

    cases = {case["id"]: case for case in fixture["searches"]}
    for case in fixture["multi_turn"]:
        initial = cases[case["initial"]]
        continued = SearchSession.objects.create(owner_user_id=owner, locale=initial["locale"],
                                                 expires_at=future)
        refine(continued.pk, user_id=owner, guest_hash=None, if_match="0",
               message=initial["message"], model=Model(translate(initial["criteria"])),
               category_rules=categories.get)
        untrusted = case.get("untrusted_listing")
        selected = None
        if untrusted and untrusted["listing_id"] not in {"camera-hidden", "phone-withdrawn"}:
            selected = fixture_id(untrusted["listing_id"])
        adapter = Model(translate(case["patch"]))
        result = refine(continued.pk, user_id=owner, guest_hash=None, if_match="1",
                        message=case["message"], model=adapter,
                        category_rules=categories.get, active_listing_id=selected)
        assert not result.clarification, case["id"]
        expected = {fixture_id(key) for key in case["exact"]}
        assert set(result.exact_listing_ids) == expected, case["id"]
        if selected is not None:
            assert "active_listing" in adapter.calls[0][1]
            assert untrusted["description"] not in str(adapter.calls[0][1])

    session = sessions["en-45"]
    active = fixture_id("phone-black")
    model = Model()
    options = dict(user_id=owner, guest_hash=None, if_match="1", message="Tell me about it.",
                   category_rules=categories.get, active_listing_id=active)
    assert refine(session, model=model, **options).version == 2
    assert model.calls[0][1]["active_listing"]["facts"]["attributes.storage_gb"] == 128
    assert compare_listings([active, fixture_id("phone-unknown")])[1]["unknown_fields"] == [
        "attributes.storage_gb",
    ]
    options["if_match"] = "2"
    options["active_listing_id"] = None
    for patch in ({"price_min_cents": 200, "price_max_cents": 50},
                  {"action": "purchase"}, {"validated_attributes": {"storage_gb": "128"}}):
        result = refine(session, model=Model(patch), **options)
        assert result.clarification and result.version == 2
    try:
        refine(session, model=Model(outcome=Outcome.FAILED), **options)
    except ApiProblem as error:
        assert error.status == 503 and error.body["retryable"]
    else:
        raise AssertionError("A failed provider did not return a retry")
    assert SearchSession.objects.get(pk=session).criteria_version == 2
    blocked = Model()
    try:
        refine(session, model=blocked, **(options | {"user_id": uuid4()}))
    except ApiProblem as error:
        assert error.status == 404 and not blocked.calls
    else:
        raise AssertionError("Another buyer accessed the session")

    consent = {"version": 1, "personalization": True, "conversation": False}

    def authorize(user_id, purpose):
        assert user_id == owner
        key = "conversation" if purpose == "conversation_recommendations" else "personalization"
        return {"allowed": consent[key], "consent_version": consent["version"]}

    def record(kind):
        return record_signal(owner, kind, active, authorize=authorize, expires_at=future)

    def changes(version, purpose):
        return {
            "type": "identity.consent_changed", "producer": "Identity",
            "aggregate_id": str(owner), "aggregate_version": version,
            "data": {"user_id": str(owner), "purpose": purpose, "enabled": False,
                     "consent_version": version},
        }

    assert not record("conversation") and recommend(owner, authorize=authorize) == []
    consent.update(version=2, conversation=True)
    assert record("conversation") and recommend(owner, authorize=authorize) == [active]
    consent.update(version=3, conversation=False)
    assert not record("conversation") and recommend(owner, authorize=authorize) == []
    assert RecommendationSignal.objects.filter(user_id=owner, consent_version=2).exists()
    assert record("favorite") and recommend(owner, authorize=authorize) == [active]
    assert apply_consent_event(changes(3, "conversation_recommendations")) == 1
    assert recommend(owner, authorize=authorize) == [active]
    consent.update(version=4, personalization=False, conversation=True)
    assert not record("conversation") and not record("view")
    assert recommend(owner, authorize=authorize) == []
    assert refine(session, model=Model(), **options).version == 3
    consent.update(version=5, personalization=True)
    assert record("conversation")
    consent.update(version=6)
    assert recommend(owner, authorize=authorize) == []
    assert record("view")
    assert apply_consent_event(changes(6, "recommendation_history")) == 2
    assert recommend(owner, authorize=authorize) == [active]
    assert apply_consent_event(changes(6, "recommendation_history")) == 0
    transaction.set_rollback(True)

from concurrent.futures import ThreadPoolExecutor
from django.db import connections

concurrent_schema = sql.Identifier("kapo_search_quota_" + uuid4().hex)
with connection.cursor() as cursor:
    cursor.execute(sql.SQL("CREATE SCHEMA {} AUTHORIZATION ai_search").format(concurrent_schema))
try:
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            sql.SQL("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA {}").format(
                concurrent_schema
            )
        )
        cursor.execute("SET LOCAL ROLE ai_search")
        cursor.execute(sql.SQL("SET LOCAL search_path TO {}").format(concurrent_schema))
        MigrationRecorder(connection).ensure_schema()
        cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(concurrent_schema))
        call_command("migrate", verbosity=0)

    def attempt(index):
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE ai_search")
                cursor.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(
                    concurrent_schema
                ))
                try:
                    return reserve(**(usage | {"network_ip": f"192.0.2.{index + 10}"}))
                except ApiProblem as error:
                    assert error.body["code"] == "GUEST_AI_LIMIT_REACHED"
                    return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=12) as workers:
        slots = list(workers.map(attempt, range(20)))
    assert sum(slot is not None for slot in slots) == 10
finally:
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(concurrent_schema))
print("Search migration, usage constraints, replay and exact PostgreSQL ranking passed.")
"""


@pytest.mark.skipif(
    os.environ.get("KAPO_TEST_SUPPLY") != "1" or not (ROOT / "artifacts/test-stack/.env").is_file(),
    reason="Requires local supply PostgreSQL/pgvector",
)
def test_search_index_and_usage_on_postgresql():
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "kapo-test_default",
            "--env-file",
            str(ROOT / "artifacts/test-stack/.env"),
            "--mount",
            f"type=bind,source={ROOT / 'backend/ai-search'},target=/source,readonly",
            "--mount",
            f"type=bind,source={ROOT / 'tests/fixtures'},target=/fixtures,readonly",
            "-e",
            "PYTHONPATH=/source",
            "-e",
            "KAPO_TEST_OLLAMA",
            "kapo-backend:test",
            "python",
            "-c",
            PROBE,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
    )
    assert result.returncode == 0, result.stderr
    assert "exact PostgreSQL ranking passed" in result.stdout
