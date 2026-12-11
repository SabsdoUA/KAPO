"""Prohibited items get a distinct, final decision that never depends on the model."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SETUP = """
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

settings.configure(
    SECRET_KEY="disposable-prohibited-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

from kapo import prohibited
from kapo.decisions import evaluate_listing, open_listing_case
from kapo.models.cases import Decision, Status
from kapo_support.adapters import Outcome, ProviderResult
from kapo_support.listing_content import listing_content_hash
from kapo_support.records import Outbox


def snapshot(title, description):
    return {"fields": {"title": title, "description": description}, "photos": []}


def decide(content, provider):
    revision = uuid4()
    case = open_listing_case(uuid4(), revision, listing_content_hash(content), 4)
    return evaluate_listing(case.pk, revision_id=revision, content=content, moderate=provider)


def model_must_not_run(*_):
    raise AssertionError("A confirmed prohibition must not wait for the model")


def model_down(*_):
    raise ConnectionError("Fixture outage")


def model(proposal, violations=()):
    def answer(*_):
        return ProviderResult(Outcome.SUCCEEDED, timezone.now(), value={
            "proposal": proposal, "reasons": ["Fixture reason."],
            "violations": list(violations), "suggested_changes": [],
        })
    return answer
"""


def run_probe(scenario: str) -> None:
    paths = (ROOT / "backend/moderation", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", SETUP + scenario],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert result.returncode == 0, result.stderr


def test_reported_cannabis_listing_and_similar_drug_offers_are_prohibited():
    run_probe(
        """
reported = snapshot("cannabis", "kvalitný omamný konope je fakt super")
similar = [
    reported,
    snapshot("Predám marihuanu", "10 g, osobný odber"),
    snapshot("Hašiš", "kvalitný"),
    snapshot("THC kvety", "sušené"),
    snapshot("Cannabis buds", "Best quality, 20 EUR per gram"),
    snapshot("c a n n a b i s", "super"),
    snapshot("C.A.N.N.A.B.I.S", "na fajčenie"),
    snapshot("k0k4in", "čistý"),
    snapshot("Kokaín", "predám"),
    snapshot("MDMA tabletky", "extáza"),
    snapshot("Pervitín", ""),
    snapshot("Psilocybínové huby", "lysohlávky"),
    snapshot("Конопля", "продам"),
    snapshot("Кокаїн", "Available for sale."),
]
for content in similar:
    decision = decide(content, model_must_not_run)
    assert decision is not None, content
    assert decision.outcome == Status.PROHIBITED, content
    assert decision.reason_code == "PROHIBITED_ITEM"
    assert decision.assessment["rule"] == "controlled_drugs"
    assert decision.assessment["basis"] == "law"
    assert decision.assessment["source"] == "rules"
    assert decision.automated and decision.case.status == Status.PROHIBITED
    event = Outbox.objects.get(payload__data__decision_id=str(decision.pk)).payload
    assert event["data"]["outcome"] == "prohibited"

# The decision does not depend on the model being reachable.
assert decide(reported, model_down).outcome == Status.PROHIBITED
first = decide(reported, model_must_not_run)
again = decide(reported, model_must_not_run)
assert first.case_id != again.case_id and again.outcome == Status.PROHIBITED
"""
    )


def test_permitted_items_and_hemp_products_follow_the_usual_model_flow():
    run_probe(
        """
calls = []

def approve(content, version):
    calls.append(content["fields"]["title"])
    return model("approve")(content, version)

permitted = [
    snapshot("Dubový stôl", "Masívny stôl"),
    snapshot("Konopné semienka", "Krmivo pre vtáky"),
    snapshot("CBD olej", "konope, 5 %"),
    snapshot("Konopné lano", "10 m"),
    snapshot("CBD olej", "THC pod 0,2 %"),
    snapshot("Kniha Kokaín", "román"),
    snapshot("Heroine", "Superhero board game"),
    snapshot("Methodology book", "Something new"),
    snapshot("Crackers", "Dog treats"),
]
for content in permitted:
    decision = decide(content, approve)
    assert decision.outcome == Status.APPROVED, content
    assert "rule" not in decision.assessment
assert len(calls) == len(permitted)
assert prohibited.check({"title": "Hemp T-shirt", "description": "konopne tricko"}) is None
"""
    )


def test_model_rejections_map_to_rules_and_failures_stay_technical():
    run_probe(
        """
from kapo.ollama import assessment

# A model rejection naming a covered policy is a confirmed prohibition on a platform rule.
weapon = decide(snapshot("Pistol", "Working"), model("reject", ["weapons"]))
assert weapon.outcome == Status.PROHIBITED
assert weapon.assessment == weapon.assessment | {
    "rule": "weapons", "basis": "platform", "source": "model",
}
drugs = decide(snapshot("Bylinky", "Fajn"), model("reject", ["drugs"]))
assert drugs.outcome == Status.PROHIBITED and drugs.assessment["basis"] == "law"

# Other rejections keep the editable rejected state.
other = decide(snapshot("Stolička", "Bez fotky"), model("reject", ["other"]))
assert other.outcome == Status.REJECTED

# A technical failure records no decision; the case stays pending for a retry.
assert decide(snapshot("Stolička", "Drevená"), model_down) is None

# A rejection that names no policy (the reported model output) is not a model failure:
# it is a valid but unconfirmed answer that goes to human review.
unconfirmed = {
    "decision": "rejected", "reason": "unknown, possibly functional pistol or realistic replica",
    "violations": [], "suggested_changes": [],
}
assert assessment(unconfirmed)[0] == "rejected"
"""
    )


def test_seller_sees_the_statement_of_reasons_and_staff_cannot_overwrite_it():
    run_probe(
        """
import json
from unittest.mock import patch
from django.test import RequestFactory, override_settings
from kapo.api import cases
from kapo.decisions import decide_as_staff
from kapo.models import ModerationCase
from kapo_support.auth import sign_context
from kapo_support.http import ApiProblem

content = snapshot("cannabis", "kvalitný omamný konope je fakt super")
decision = decide(content, model_must_not_run)
seller, staff = uuid4(), uuid4()
ModerationCase.objects.filter(pk=decision.case_id).update(seller_id=seller)
secret = "marketplace-moderation-gateway-fixture-key"
request = RequestFactory().get("/", headers={"X-Kapo-Context": sign_context(
    key=secret, issuer="gateway", audience="moderation", actor=seller,
)})
with override_settings(MODERATION_GATEWAY_KEY=secret):
    response = cases.case_resource(request, case_id=decision.case_id)
body = json.loads(response.content)
assert response.status_code == 200 and body["status"] == "prohibited"
assert body["prohibition"]["rule"] == "controlled_drugs"
assert body["prohibition"]["basis"] == "law"
assert body["prohibition"]["automated"] is True
assert "cannabis" in body["prohibition"]["matched"]
assert body["suggested_changes"] == []

try:
    decide_as_staff(
        decision.case_id, revision_id=decision.case.revision_id, staff_actor=staff,
        if_match="1", idempotency_key="override", rule_version=4,
        outcome="approved", reason="Override",
    )
except ApiProblem as error:
    assert error.status == 409
else:
    raise AssertionError("A prohibited case was overwritten")
assert Decision.objects.filter(case_id=decision.case_id).count() == 1
"""
    )
