"""Verify exact revisions, failure handling and atomic decision history."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_moderation_preserves_pending_on_outage_and_records_exact_decisions():
    code = """
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.utils import timezone

settings.configure(
    SECRET_KEY="disposable-moderation-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

from kapo.decisions import decide_as_staff, evaluate_listing, open_listing_case
from kapo.models import Decision
from kapo.models.cases import Status
from kapo_support.adapters import Outcome, ProviderResult
from kapo_support.http import ApiProblem
from kapo_support.listing_content import listing_content_hash
from kapo_support.records import Outbox

content = {"title": "Oak desk", "description": "A solid wood desk."}
digest = listing_content_hash(content)
listing, revision, staff = uuid4(), uuid4(), uuid4()
case = open_listing_case(listing, revision, digest, 2)
assert open_listing_case(listing, revision, digest, 3).pk == case.pk


def problem(status, operation):
    try:
        operation()
    except ApiProblem as error:
        assert error.status == status, error.body
    else:
        raise AssertionError(f"Expected {status}")


def outage(*_):
    raise ConnectionError("Fixture unavailable")


def evaluate(provider, **changes):
    return evaluate_listing(case.pk, **({"revision_id": revision, "content": content} | changes),
                            moderate=provider)


problem(409, lambda: open_listing_case(listing, revision, "a" * 64, 2))
problem(409, lambda: evaluate(outage, revision_id=uuid4()))
problem(409, lambda: evaluate(outage, content={"title": "Unrelated snapshot"}))
assert evaluate(outage) is None
case.refresh_from_db()
assert case.status == Status.PENDING and case.version == 0 and not Outbox.objects.exists()


def uncertain(payload, rule):
    assert not connection.in_atomic_block
    assert payload == content and rule == "2"
    return ProviderResult(Outcome.SUCCEEDED, timezone.now(), value={"proposal": "approve"})


decision = evaluate(uncertain)
assert decision.automated and decision.outcome == Status.REVIEW_REQUIRED
assert decision.rule_version == 2 and decision.staff_actor is None


def review(**changes):
    values = {
        "revision_id": revision, "staff_actor": staff, "if_match": "1",
        "idempotency_key": "review", "rule_version": 2,
        "outcome": "approved", "reason": "Verified catalog policy.",
    }
    return decide_as_staff(case.pk, **(values | changes))


problem(409, lambda: review(revision_id=uuid4()))
problem(409, lambda: review(rule_version=1))
problem(412, lambda: review(if_match="0"))
approved = review()
assert review().pk == approved.pk
problem(409, lambda: review(reason="Different reason"))
assert evaluate(outage) is None
assert approved.staff_actor == staff and approved.version == 2 and not approved.automated
assert Decision.objects.count() == Outbox.objects.count() == 2
published = Outbox.objects.order_by("aggregate_version").last().payload
assert published["data"]["revision_id"] == str(revision)
assert published["data"]["outcome"] == "approved"
assert "reason" not in published["data"] and "staff_actor" not in published["data"]
try:
    Decision.objects.filter(pk=approved.pk).update(reason="Rewritten history")
except IntegrityError:
    pass
else:
    raise AssertionError("Decision history allowed an update")

import json
from unittest.mock import patch
from django.test import RequestFactory, override_settings
from kapo.api import cases
from kapo.models import ModerationCase
from kapo.supply_events import listing_submissions
from kapo_support.auth import sign_context
from kapo_support.records import Inbox

new_revision, seller, stranger = uuid4(), uuid4(), uuid4()
event = {
    "event_id": str(uuid4()), "type": "listing.submitted", "producer": "Marketplace",
    "schema_version": 1, "aggregate_id": str(new_revision), "aggregate_version": 1,
    "data": {"revision_id": str(new_revision), "listing_id": str(listing),
             "seller_id": str(seller), "content_hash": digest},
}
commits = []
consumer = listing_submissions(lambda *_: None, rule_version=2)
for _ in range(2):
    consumer.handle(json.dumps(event).encode(), source=("fixture", 0, 1),
                    commit=lambda: commits.append(True))
assert len(commits) == 2 and Inbox.objects.count() == 1
assert ModerationCase.objects.get(pk=new_revision).seller_id == seller
secret = "marketplace-moderation-gateway-fixture-key"
factory = RequestFactory()

def staff_gate(actor, action, *args):
    if actor != staff:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Staff access is required.")

def review_call(view, actor, *, payload=None, **kwargs):
    headers = {"If-Match": "0", "Idempotency-Key": "review-case"}
    if actor is not None:
        headers["X-Kapo-Context"] = sign_context(
            key=secret, issuer="gateway", audience="moderation", actor=actor
        )
    return view(factory.generic(
        "GET" if payload is None else "POST", "/",
        data="" if payload is None else json.dumps(payload),
        content_type="application/json", headers=headers,
    ), **kwargs)

with override_settings(
    MODERATION_GATEWAY_KEY=secret, SECRET_KEY="fixture-secret-for-moderation-pagination",
), patch.object(cases, "_staff", side_effect=staff_gate), patch.object(
    cases, "signed_json", return_value={"content_hash": digest, "fields": content, "photos": []}
):
    assert review_call(cases.review_queue, None).status_code == 401
    assert review_call(cases.review_queue, seller).status_code == 403
    assert review_call(cases.case_resource, stranger, case_id=new_revision).status_code == 404
    seller_case = review_call(cases.case_resource, seller, case_id=new_revision)
    assert seller_case.status_code == 200 and "review" not in json.loads(seller_case.content)
    staff_case = review_call(cases.case_resource, staff, case_id=new_revision)
    assert json.loads(staff_case.content)["review"]["fields"] == content
    payload = {"revision_id": str(new_revision), "outcome": "approved",
               "reason": "Fixture approved.", "rule_version": 2}
    denied = review_call(cases.review_decision, seller, case_id=new_revision, payload=payload)
    assert denied.status_code == 403
    # A staff grant does not cover the reviewer's own listing.
    ModerationCase.objects.filter(pk=new_revision).update(seller_id=staff)
    own = review_call(cases.review_decision, staff, case_id=new_revision, payload=payload)
    assert own.status_code == 403
    assert ModerationCase.objects.get(pk=new_revision).status == Status.PENDING
    ModerationCase.objects.filter(pk=new_revision).update(seller_id=seller)
    answer = review_call(cases.review_decision, staff, case_id=new_revision, payload=payload)
    assert answer.status_code == 201 and answer["Cache-Control"] == "no-store"
    seller_result = review_call(cases.case_resource, seller, case_id=new_revision)
    assert json.loads(seller_result.content)["reason"] == "Fixture approved."

from datetime import timedelta
from kapo.automation import assess_one, MAX_ATTEMPTS
from kapo.models import ModerationCase

snapshot = {"fields": {"title": "Desk", "description": "Wooden desk"}, "photos": []}
retryable = open_listing_case(uuid4(), uuid4(), listing_content_hash(snapshot), 2)
ModerationCase.objects.exclude(pk=retryable.pk).filter(status=Status.PENDING).update(
    next_attempt_at=timezone.now() + timedelta(hours=1)
)
with override_settings(
    MODERATION_OLLAMA_URL="http://127.0.0.1:1",
    MODERATION_OLLAMA_MODEL="qwen3:0.6b",
    MARKETPLACE_MODERATION_KEY=secret,
), patch(
    "kapo.automation.signed_json",
    return_value={"snapshot": snapshot, "category": {"en": "Furniture"}},
):
    assert assess_one()
    retryable.refresh_from_db()
    assert retryable.status == Status.PENDING and retryable.attempts == 1
    assert not assess_one()
    ModerationCase.objects.filter(pk=retryable.pk).update(next_attempt_at=timezone.now())
    assert assess_one()
    retryable.refresh_from_db()
    assert retryable.status == Status.UNAVAILABLE and retryable.attempts == MAX_ATTEMPTS
    assert retryable.decisions.get().reason_code == "MODERATION_UNAVAILABLE"
    assert not assess_one()

from kapo.ollama import OllamaModeration, assessment

with patch("kapo.ollama.HTTPConnection") as connection:
    connection.return_value.getresponse.side_effect = TimeoutError
    provider = OllamaModeration("http://127.0.0.1:11434", "qwen3:0.6b")
    assert provider.moderate({"title": "Desk"}, "2").outcome == Outcome.FAILED
    connection.assert_called_once_with("127.0.0.1", 11434, timeout=22)
    connection.return_value.close.assert_called_once()
valid = {
    "decision": "approved", "reason": "Ordinary furniture.",
    "violations": [], "suggested_changes": [],
}
assert assessment(valid)[0] == "approved"
with patch("kapo.ollama.HTTPConnection") as connection:
    response = connection.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({
        "done_reason": "stop", "message": {"content": json.dumps(valid)},
    }).encode()
    for fields, expected in (
        ({"title": "Working firearm", "description": "Includes a toy case."},
         Status.REVIEW_REQUIRED),
        # A confirmed drug offer is prohibited by rule before the model's approval counts.
        ({"title": "\u041a\u043e\u043a\u0430\u0457\u043d", "description": "Available for sale."},
         Status.PROHIBITED),
    ):
        guarded_revision = uuid4()
        guarded = open_listing_case(uuid4(), guarded_revision, listing_content_hash(fields), 3)
        guarded_decision = evaluate_listing(
            guarded.pk, revision_id=guarded_revision, content=fields, moderate=provider.moderate,
        )
        assert guarded_decision.outcome == expected
    toy = provider.moderate({"title": "Foam toy gun"}, "3")
    assert toy.value["proposal"] == "approve"
invalid_responses = (valid | {"extra": True}, valid | {"violations": ["drugs"]})
for invalid in invalid_responses:
    try:
        assessment(invalid)
    except ValueError:
        continue
    raise AssertionError("An invalid assessment was accepted")
"""
    paths = (ROOT / "backend/moderation", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
