import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_marketplace_projection_is_owner_scoped_and_signed():
    source = """
import json
from uuid import uuid4
import django
from django.conf import settings
from django.core.management import call_command
from django.test import RequestFactory
from kapo_support.auth import sign_context
key = "integration-only-marketplace-signing-key"
settings.configure(
    SECRET_KEY="test", INSTALLED_APPS=["kapo"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    USE_TZ=True, DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    MARKETPLACE_IDENTITY_REPUTATION_KEY=key,
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
from kapo.models import CompletedSale, PublishedRating
from kapo.reputation import profile_reputation
owner, unrelated = uuid4(), uuid4()
CompletedSale.objects.create(transaction_item_id=uuid4(), seller_id=owner)
CompletedSale.objects.create(transaction_item_id=uuid4(), seller_id=unrelated)
for recipient, stars in ((owner, 3), (owner, 5), (unrelated, 1)):
    PublishedRating.objects.create(review_id=uuid4(), recipient_id=recipient, rating=stars)
factory = RequestFactory()
assert profile_reputation(factory.get("/"), owner).status_code == 401
token = sign_context(key=key, issuer="identity", audience="marketplace")
response = profile_reputation(factory.get("/", headers={"X-Kapo-Context": token}), owner)
assert json.loads(response.content) == {
    "review_count": 2, "completed_sales": 1, "average_rating": 4.0,
}
"""
    paths = ("backend/marketplace", "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", source],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(str(ROOT / path) for path in paths)},
        capture_output=True,
        text=True,
        timeout=40,
    )
    assert result.returncode == 0, result.stderr
