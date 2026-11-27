from test_listing_lifecycle import run_probe


def test_reconciled_favorites_preserve_saves_and_remain_account_scoped():
    run_probe(
        """
import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError
from django.test import RequestFactory, override_settings
from django.utils import timezone
from kapo_support.auth import sign_context

from kapo.favorites import favorites
from kapo.models import Favorite

actor, outsider = uuid4(), uuid4()
shared, legacy_only, unmapped = uuid4(), uuid4(), uuid4()
legacy = Favorite.objects.create(legacy_user_id=7, listing_id=shared)
Favorite.objects.create(legacy_user_id=7, listing_id=legacy_only)
Favorite.objects.create(legacy_user_id=8, listing_id=unmapped)
Favorite.objects.create(user_id=actor, listing_id=shared)
Favorite.objects.create(user_id=outsider, listing_id=shared)
older = timezone.now() - timedelta(days=1)
Favorite.objects.filter(pk=legacy.pk).update(created_at=older)

def reconcile(links):
    output = StringIO()
    with patch("sys.stdin", StringIO(json.dumps(links))):
        call_command("reconcile_alpha_favorites", stdout=output)
    return output.getvalue()

try:
    reconcile([[7, str(actor)], [7, str(outsider)]])
except CommandError:
    assert Favorite.objects.filter(legacy_user_id=7).count() == 2
else:
    raise AssertionError("Conflicting Identity links were accepted")

assert "Reconciled 2 favorites. 1 favorites await" in reconcile([[7, str(actor)]])
assert "Reconciled 0 favorites. 1 favorites await" in reconcile([[7, str(actor)]])
assert Favorite.objects.get(user_id=actor, listing_id=shared).created_at == older

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()

def call(method, owner, listing_id=None):
    token = sign_context(key=key, issuer="gateway", audience="marketplace", actor=owner)
    request = factory.generic(method, "/", headers={"X-Kapo-Context": token})
    return favorites(request, listing_id=listing_id)

def listing_ids(owner):
    return {item["listing_id"] for item in json.loads(call("GET", owner).content)["items"]}

with override_settings(MARKETPLACE_GATEWAY_KEY=key):
    assert listing_ids(actor) == {str(shared), str(legacy_only)}
    assert listing_ids(outsider) == {str(shared)}
    assert call("DELETE", outsider, legacy_only).status_code == 204
    assert str(legacy_only) in listing_ids(actor)
    assert call("DELETE", actor, shared).status_code == 204
    assert listing_ids(outsider) == {str(shared)}
assert Favorite.objects.get(legacy_user_id=8).listing_id == unmapped
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
"""
    )
