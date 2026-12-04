"""Exercise the maintained projection and the Alpha search turn without network sockets."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV = {
    **os.environ,
    "PYTHONIOENCODING": "utf-8",
    "PYTHONPATH": os.pathsep.join(
        map(str, (ROOT / "backend/ai-search", ROOT / "packages/service-support"))
    ),
    "APP_ENV": "test",
    "DJANGO_SETTINGS_MODULE": "kapo.settings",
    "AI_SEARCH_LOCAL_SQLITE": ":memory:",
    "AI_SEARCH_SERVICE_SECRET": "search-regressions-disposable-secret",
}


def run(*arguments):
    process = subprocess.run(
        [sys.executable, *arguments],
        cwd=ROOT,
        env=ENV,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert process.returncode == 0, process.stderr
    return process.stdout


def test_labeled_title_intent_and_followup_results():
    report = json.loads(
        run(
            "scripts/test/evaluate_search.py",
            "--fixture",
            "tests/fixtures/indexed_search_cases.json",
            "--noise",
            "1010",
            "--multi-turn",
            "--indexed",
        )
    )
    scores = report["results"]["all"]
    assert scores["recall_ndcg_at_10"] == [1, 1]
    assert scores["top_correct"] == scores["top_required"]
    assert scores["invalid_matches"] == scores["fabricated"] == 0
    assert report["followups"]["en"]["exact_sets"] == 3


def test_turn_uses_projection_and_rechecks_owner_after_revision_changes():
    run(
        "-c",
        """
import django
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.utils import timezone

django.setup()
call_command("migrate", verbosity=0)

from kapo.marketplace import catalog_page, source_snapshots
from kapo.indexing import reconcile
from kapo.models import SearchSession
from kapo.providers.offline import FallbackSearch, OfflineSearch
from kapo.search_api import _search_turn
from kapo_support.adapters import Outcome, ProviderResult

category, item, actor = uuid4(), uuid4(), uuid4()
snapshot = {
    "listing_id": str(item), "approved_revision_id": str(uuid4()), "category": str(category),
    "source_version": 1, "title": "Sony A6000", "description": "Charger included.",
    "price_cents": 12000, "condition": "used", "eligible": True,
    "created_at": timezone.now().isoformat(),
}
owner = snapshot.copy()
calls = []


def exchange(request):
    calls.append(request)
    if "categories" in request:
        return {"categories": {str(category): {"labels": {"en": "Cameras"}, "attributes": {}}}}
    if "listing_ids" in request:
        if not owner["eligible"]:
            return {"items": []}
        return {"items": [{"id": str(item), "version": owner["source_version"]}]}
    if "preview_ids" in request:
        return {"items": []}
    if "snapshot_ids" in request:
        return {"items": [owner.copy()]}
    if "after" in request:
        return {"items": [snapshot.copy()], "categories": {}, "next": None}
    raise AssertionError(request)


class Unavailable:
    def interpret_search(self, *args):
        return ProviderResult(Outcome.FAILED, timezone.now())


def turn(message):
    session = SearchSession.objects.create(
        owner_user_id=actor, locale="en", expires_at=timezone.now() + timedelta(minutes=5)
    )
    result, cards, _ = _search_turn(
        SimpleNamespace(headers={"If-Match": "0"}), SimpleNamespace(actor=actor),
        session, None, message, [], None,
    )
    assert not result.clarification
    return [card["id"] for card in cards["exact_matches"]]


with (
    patch("kapo.marketplace._request", side_effect=exchange),
    patch(
        "kapo.search_api._models",
        return_value=(FallbackSearch(Unavailable(), OfflineSearch()), None),
    ),
):
    catalog_page(None)
    assert turn("New Sony A6000 with charger") == []
    assert turn("Used Sony A6000 with charger") == [str(item)]
    assert turn("Sony A6000 with charger") == [str(item)]
    assert not any("after" in request for request in calls[1:])
    owner.update(source_version=2, title="Canon EOS R50", approved_revision_id=str(uuid4()))
    assert turn("Sony A6000") == []  # Later owner revision blocks the stale hit.
    reconcile(source_snapshots([item]))
    reconcile(source_snapshots([item]))  # A duplicate is idempotent.
    catalog_page(None)  # An older backfill page cannot replace the newer revision.
    assert turn("Canon EOS R50") == [str(item)]
    owner.update(source_version=3, eligible=False)
    assert turn("Canon EOS R50") == []
    reconcile(source_snapshots([item]))
    catalog_page(None)
    assert turn("Canon EOS R50") == []
    owner.update(
        source_version=4, eligible=True, approved_revision_id=str(uuid4()),
        title="GUCCI Diana bag", description="Brown leather. Includes box and dust bag.",
        price_cents=100000,
    )
    reconcile(source_snapshots([item]))
    assert turn("GUCCI Diana bag") == [str(item)]
    assert turn("I want to buy a women's purse") == [str(item)]
    assert turn("I want to buy a women’s handbag") == [str(item)]
    assert turn("Hľadám dámsku kabelku") == [str(item)]
    assert turn("Chcem kúpiť pre svoju priateľku dámsku kabelku") == [str(item)]
    assert turn("I want to buy my girlfriend a handbag") == [str(item)]
    assert turn("Chcem kúpiť pre svoju priateľku dámsku kabelku do 500 €") == []
    assert turn("I want to buy a women's purse under €500") == []
    assert turn("women's wallet") == []
    for query in (
        "Я хочу купити жіночу сумку", "Ich suche eine Handtasche", "Je cherche un sac à main",
        "Quiero comprar un bolso", "Szukam damską torebkę", "ハンドバッグを探しています",
        "我想买一个手提包", "أبحث عن حقيبة يد",
    ):
        assert turn(query) == [str(item)], query
    for query in (
        "Je cherche un sac à main à moins de 500 €", "Bolso hasta 500 euros",
        "ハンドバッグ 500ユーロ以下", "Ich suche eine neue Handtasche",
    ):
        assert turn(query) == [], query

    for translated, expected in (
        ("bag with dust bag", [str(item)]),
        ("bag without dust bag", []),
    ):
        with patch("kapo.search_api._models") as models:
            interpreter = SimpleNamespace(interpret_search=lambda *args: ProviderResult(
                Outcome.SUCCEEDED, timezone.now(),
                value={"query": translated, "patch": {}, "clarify": False},
            ))
            models.return_value = (interpreter, None)
            assert turn("ขอกระเป๋าถือ") == expected

    # The local model is consulted only when the deterministic reading needs clarification.
    spoken = "bag for around 900"
    with patch("kapo.search_api._models") as models:
        primary = SimpleNamespace(interpret_search=lambda *args: ProviderResult(
            Outcome.SUCCEEDED, timezone.now(),
            value={"query": "bag", "patch": {}, "clarify": False},
        ))
        with patch.object(primary, "interpret_search", wraps=primary.interpret_search) as translate:
            models.return_value = (FallbackSearch(primary, OfflineSearch()), None)
            assert turn(spoken) == [str(item)]
            assert translate.call_args.args[0] == spoken
""",
    )


def test_whole_catalog_recency_newest_and_refinement_hint():
    run(
        "-c",
        """
import django
from datetime import timedelta
from uuid import uuid4

from django.core.management import call_command
from django.utils import timezone

django.setup()
call_command("migrate", verbosity=0)

from kapo.conversations import refine
from kapo.indexing import ListingSnapshot, reconcile
from kapo.models import SearchSession
from kapo.providers.offline import OfflineSearch

category, actor, now = uuid4(), uuid4(), timezone.now()


def listing(title, *, days, price=2000, description="Used, works well."):
    pk = uuid4()
    return pk, ListingSnapshot(
        pk, 1, uuid4(), category, title=title, description=description, price_cents=price,
        condition="used", geography="nitra", eligible=True,
        created_at=now - timedelta(days=days),
    )


brass, brass_row = listing("Brass desk lamp", days=40)
fresh, fresh_row = listing("Desk lamp with dimmer", days=1, price=3000)
noise = [listing(f"Desk lamp {i}", days=2 + i % 20)[1] for i in range(600)]
reconcile([brass_row, fresh_row, *noise])


def ask(*messages, locale="en"):
    session = SearchSession.objects.create(
        owner_user_id=actor, locale=locale, expires_at=now + timedelta(minutes=5)
    )
    for message in messages:
        result = refine(
            session.pk, user_id=actor, guest_hash=None, if_match=str(session.criteria_version),
            message=message, model=OfflineSearch(), category_rules=lambda pk: {}, categories={},
        )
        session.refresh_from_db()
    return result


# The oldest listing is far outside the newest page but its title matches every word.
assert ask("brass desk lamp").exact_listing_ids[0] == brass
# A publication-age follow-up keeps the product and filters by listing age.
recent = ask("desk lamp", "only listings added this week")
assert recent.criteria.published_within_days == 7
ages = {row.listing_id: row.created_at for row in [brass_row, fresh_row, *noise]}
assert recent.exact_listing_ids and brass not in recent.exact_listing_ids
assert all(now - ages[pk] <= timedelta(days=7) for pk in recent.exact_listing_ids)
# Newest-first ordering over the whole filtered scope.
newest = ask("newest desk lamp")
assert newest.exact_listing_ids[0] == fresh
# A strict budget keeps the filter and names the concrete refinement.
cheap = ask("brass desk lamp under €10")
assert cheap.criteria.price_max_cents == 999
assert cheap.exact_listing_ids == ()
assert brass in {pk for pk, _ in cheap.alternatives}
assert "€20" in cheap.suggestion, cheap.suggestion
# A genuine zero result is not an error.
none = ask("kayak paddle")
assert none.exact_listing_ids == () and none.alternatives == () and not none.clarification
""",
    )
