"""Verify service-owned Identity persistence without opening native Alpha data."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_identity_probe(code, tmp_path):
    paths = (ROOT / "backend/identity", ROOT / "packages/service-support")
    setup = """
import django
from django.conf import settings
from django.core.management import call_command
import sys
from pathlib import Path
settings.configure(
    SECRET_KEY="identities-for-integration-tests-only",
    INSTALLED_APPS=["kapo_support", "kapo"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                          "NAME": str(Path(sys.argv[1]) / "probe.sqlite3")}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField", USE_TZ=True,
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
"""
    result = subprocess.run(
        [sys.executable, "-c", setup + code, str(tmp_path)],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr


def test_identity_normalization_and_reconciliation(tmp_path):
    run_identity_probe(
        """
from pathlib import Path
from contextlib import closing
from io import BytesIO
import sqlite3
import sys
from django.db import IntegrityError, transaction
from PIL import Image
from kapo.alpha_import import import_verified_accounts
from kapo.models import AlphaAccountLink, ExternalIdentity, PrivateProfile, Session, User

User.objects.create(email="  Existing@Kapo.invalid  ")
assert User.objects.get(email="existing@kapo.invalid").password_hash is None
try:
    with transaction.atomic():
        User.objects.create(email="EXISTING@kapo.invalid")
except IntegrityError:
    pass
else:
    raise AssertionError("Duplicate normalized address")
source = Path(sys.argv[1]) / "identity.sqlite3"
with closing(sqlite3.connect(source)) as database:
    database.executescript('''
        CREATE TABLE account (id INTEGER PRIMARY KEY, email TEXT);
        CREATE TABLE identity (issuer TEXT, subject TEXT, account_id INTEGER);
        INSERT INTO account VALUES (7, 'fixture@kapo.invalid');
        INSERT INTO identity VALUES ('https://accounts.google.com', 'verified-subject', 7);
    ''')
    database.executescript('''
        CREATE TABLE profile (
            account_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, last_name TEXT,
            phone TEXT, country TEXT, city TEXT, shipping_address TEXT, postal_code TEXT,
            avatar BLOB, revision INTEGER
        );
    ''')
    avatar = BytesIO()
    Image.new("RGB", (8, 8)).save(avatar, format="JPEG")
    database.execute(
        "INSERT INTO profile VALUES (7, 'alpha-buyer', 'Fixture', '', '', '', '', '', '', ?, 2)",
        (avatar.getvalue(),),
    )
    database.commit()
before = source.read_bytes()
assert import_verified_accounts(source) == 1
assert import_verified_accounts(source) == 0
mapping = AlphaAccountLink.objects.select_related("user").get(local_account_id=7)
assert mapping.user.email_verified_at is not None
assert mapping.user.password_hash is None
assert ExternalIdentity.objects.get(subject="verified-subject").user_id == mapping.user_id
profile = PrivateProfile.objects.get(user_id=mapping.user_id)
assert profile.username == "alpha-buyer" and profile.revision == 2
assert bytes(profile.avatar) == avatar.getvalue()
assert not Session.objects.exists()
assert source.read_bytes() == before
with closing(sqlite3.connect(source)) as database:
    database.executescript('''
        INSERT INTO account VALUES (8, 'existing@kapo.invalid');
        INSERT INTO identity VALUES ('https://accounts.google.com', 'different-subject', 8);
    ''')
try:
    import_verified_accounts(source)
except ValueError as error:
    assert "ownership linking" in str(error)
else:
    raise AssertionError("Matching email must not authorize linking")
assert not AlphaAccountLink.objects.filter(local_account_id=8).exists()
""",
        tmp_path,
    )


def test_privacy_models_preserve_default_consent_and_history(tmp_path):
    run_identity_probe(
        """
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from kapo.models import ConsentRecord, PrivacyPreferences, ProfileVerification, Restriction, User

user = User.objects.create(email="person@kapo.invalid")
staff = User.objects.create(email="staff@kapo.invalid")
preferences = PrivacyPreferences.objects.create(user=user)
assert not preferences.conversation_opt_in and preferences.consent_version == 0
grant = ConsentRecord.objects.create(
    user=user, purpose="conversation_recommendations", granted=True, policy_version="v1"
)
ConsentRecord.objects.create(
    user=user, purpose="conversation_recommendations", granted=False, policy_version="v1"
)
grant.granted = False
try:
    grant.save()
except ValidationError:
    pass
else:
    raise AssertionError("Existing consent history must remain unchanged")
assert ConsentRecord.objects.filter(user=user, granted=True).count() == 1
now = timezone.now()
try:
    with transaction.atomic():
        Restriction.objects.create(
            user=user, reason="fixture", action_scope="listings.publish", staff_actor=staff,
            effective_from=now, effective_until=now - timedelta(days=1),
        )
except IntegrityError:
    pass
else:
    raise AssertionError("Restriction cannot expire before it starts")
verification = ProfileVerification.objects.create(
    user=user, kind="identity", evidence_refs=["private-fixture-reference"]
)
assert verification.status == "pending" and verification.verified_at is None
try:
    with transaction.atomic():
        ProfileVerification.objects.filter(pk=verification.pk).update(status="verified")
except IntegrityError:
    pass
else:
    raise AssertionError("Verification requires an authoritative timestamp")
""",
        tmp_path,
    )


def test_password_accounts_and_revocable_sessions(tmp_path):
    run_identity_probe(
        """
from django.utils import timezone
from kapo_support.auth import SessionState
from kapo_support.http import ApiProblem
from kapo.accounts import (
    challenge_token, login, register, request_recovery, resend_verification, reset_password,
    resolve_session, revoke_session, verify_email,
)
from kapo.models import AccountMail, Session, User, VerificationChallenge

email = "buyer@kapo.invalid"
original = "old-password-fixture"
updated = "new-password-fixture"
register(email, original, "sk", client_scope="local-test")
register(email.upper(), original, "sk", client_scope="local-test")
assert User.objects.count() == AccountMail.objects.count() == 1
resend_verification(email, client_scope="local-test")
resend_verification("absent@kapo.invalid", client_scope="local-test")
assert AccountMail.objects.count() == 2
verification, resent = VerificationChallenge.objects.order_by("expires_at")
token = challenge_token(verification)
assert token != verification.token_hash
try:
    login(email, original, client_scope="local-test")
except ApiProblem as error:
    assert error.status == 401
else:
    raise AssertionError("Unverified account signed in")
verify_email(token, client_scope="local-test")
try:
    verify_email(token, client_scope="local-test")
except ApiProblem as error:
    assert error.status == 400
else:
    raise AssertionError("Verification was reusable")
try:
    verify_email(challenge_token(resent), client_scope="local-test")
except ApiProblem as error:
    assert error.status == 400
else:
    raise AssertionError("A second verification link stayed valid")
resend_verification(email, client_scope="local-test")
assert AccountMail.objects.count() == 2
first = login(email, original, client_scope="local-test")
assert resolve_session("").state == SessionState.ABSENT
assert resolve_session(first.token).actor == first.user_id
assert not Session.objects.filter(token_hash=first.token).exists()
request_recovery("absent@kapo.invalid", client_scope="local-test")
request_recovery(email, client_scope="local-test")
assert AccountMail.objects.count() == 3
recovery = challenge_token(VerificationChallenge.objects.get(purpose="recovery"))
reset_password(recovery, updated, client_scope="local-test")
assert resolve_session(first.token).state == SessionState.INVALID
try:
    reset_password(recovery, original, client_scope="local-test")
except ApiProblem as error:
    assert error.status == 400
else:
    raise AssertionError("Recovery was reusable")
second = login(email, updated, client_scope="local-test")
# Recovery of an unverified address replaces the registrant's password and verifies it.
claimed = "claimed@kapo.invalid"
register(claimed, "registrant-password", "en", client_scope="local-test")
request_recovery(claimed, client_scope="local-test")
owner_reset = VerificationChallenge.objects.get(user__email=claimed, purpose="recovery")
reset_password(challenge_token(owner_reset), "owner-chosen-password", client_scope="local-test")
login(claimed, "owner-chosen-password", client_scope="local-test")
try:
    login(claimed, "registrant-password", client_scope="local-test")
except ApiProblem as error:
    assert error.status == 401
else:
    raise AssertionError("The registrant password survived recovery")
revoke_session(second.token)
assert resolve_session(second.token).state == SessionState.INVALID
third = login(email, updated, client_scope="local-test")
Session.objects.filter(revoked_at__isnull=True).update(
    created_at=timezone.now().replace(year=2020), expires_at=timezone.now().replace(year=2021),
)
assert resolve_session(third.token).state == SessionState.INVALID
for index in range(31):
    try:
        login(f"missing-{index}@kapo.invalid", original, client_scope="limited-client")
    except ApiProblem as error:
        assert error.status == (401 if index < 30 else 429)
    else:
        raise AssertionError("An unknown user signed in")
""",
        tmp_path,
    )


def test_google_subject_and_explicit_linking(tmp_path):
    run_identity_probe(
        """
import os
from urllib.parse import parse_qs, urlsplit
from django.utils import timezone
from kapo.accounts import new_session
from kapo.google import start_flow, complete_flow, safe_return_path
from kapo.models import ExternalIdentity, User
from kapo_support.http import ApiProblem

os.environ["GOOGLE_CLIENT_ID"] = "synthetic-client"
os.environ["GOOGLE_REDIRECT_URI"] = "https://kapo.invalid/api/v1/auth/google/callback"
owner = User.objects.create(email="owner@kapo.invalid", email_verified_at=timezone.now())
session = new_session(owner)

def start(purpose, token=""):
    flow = start_flow(purpose, "/account/settings", token)
    params = parse_qs(urlsplit(flow.authorization_url).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["prompt"] == ["select_account"]
    assert params["nonce"][0] and params["code_challenge"][0]
    return flow, params["state"][0]

def fake(code, verifier, nonce):
    assert code == "verified-code" and len(verifier) == len(nonce) == 64
    return "subject-a", "owner@kapo.invalid", {}

flow, state = start("login")
try:
    complete_flow("verified-code", state, flow.binding, exchange_code=fake)
except ApiProblem as error:
    assert error.body["code"] == "GOOGLE_LINK_REQUIRED"
else:
    raise AssertionError("Email equality bypassed linking")
assert not ExternalIdentity.objects.exists()
linked, state = start("link", session.token)
try:
    complete_flow("verified-code", state, linked.binding, exchange_code=fake)
except ApiProblem as error:
    assert error.status == 401
else:
    raise AssertionError("Linking did not demand a current session")
issued, path = complete_flow(
    "verified-code", state, linked.binding, session.token, exchange_code=fake
)
assert issued.user_id == owner.pk and path == "/account/settings"
try:
    complete_flow("verified-code", state, linked.binding, session.token, exchange_code=fake)
except ApiProblem as error:
    assert error.status == 400
else:
    raise AssertionError("OAuth state was reusable")
known, state = start("login")
again, _ = complete_flow(
    "verified-code", state, known.binding,
    exchange_code=lambda *_: ("subject-a", "updated@kapo.invalid", {}),
)
assert again.user_id == owner.pk and User.objects.count() == 1
for path in ("//outside.invalid", "/%2foutside.invalid", "/%5coutside.invalid"):
    try:
        safe_return_path(path)
    except ValueError:
        pass
    else:
        raise AssertionError("Unsafe return target")
""",
        tmp_path,
    )


def test_authority_denies_stale_consent_and_ungranted_staff_actions(tmp_path):
    run_identity_probe(
        """
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from kapo_support.http import ApiProblem
from kapo_support.records import AuditRecord, Outbox
from kapo.models import ConsentRecord, StaffGrant, User
from kapo.privacy import (
    CONVERSATION_PURPOSE, authorize, clear_recommendation_history, restrict, update_preferences,
)

actor = User.objects.create(email="private@kapo.invalid")
staff = User.objects.create(email="staff@kapo.invalid")
assert not authorize(actor.pk, CONVERSATION_PURPOSE)["allowed"]
assert update_preferences(actor.pk, '"0"', {"conversation_opt_in": True}) == 1
assert not authorize(actor.pk, CONVERSATION_PURPOSE)["allowed"]
assert update_preferences(actor.pk, '"1"', {"personalization_enabled": True}) == 2
assert authorize(actor.pk, CONVERSATION_PURPOSE)["allowed"]
try:
    update_preferences(actor.pk, '"1"', {"conversation_opt_in": False})
except ApiProblem as error:
    assert error.status == 412
else:
    raise AssertionError("Stale preference update was accepted")
assert update_preferences(actor.pk, '"2"', {"conversation_opt_in": False}) == 3
assert not authorize(actor.pk, CONVERSATION_PURPOSE)["allowed"]
assert authorize(actor.pk, "search.refine")["allowed"]
before = authorize(actor.pk, "search.refine")["consent_version"]
operation = clear_recommendation_history(actor.pk)
assert Outbox.objects.filter(event_id=operation).exists()
assert authorize(actor.pk, "search.refine")["consent_version"] > before
assert ConsentRecord.objects.filter(user=actor, purpose=CONVERSATION_PURPOSE).count() == 2
try:
    restrict(staff.pk, actor.pk, "listings.*", "Private staff reason")
except ApiProblem as error:
    assert error.status == 403
else:
    raise AssertionError("Staff action was allowed without a grant")
StaffGrant.objects.create(user=staff, action_scope="ops.users.restrict")
restrict(staff.pk, actor.pk, "listings.*", "Private staff reason")
assert not authorize(actor.pk, "listings.publish")["allowed"]
assert authorize(actor.pk, "search.refine")["allowed"]
assert AuditRecord.objects.filter(actor=staff.pk, target=actor.pk).exists()
schema = json.loads(Path("packages/contracts/events/catalog.schema.json").read_text())
validator = Draft202012Validator(schema)
for entry in Outbox.objects.all():
    validator.validate(entry.payload)
    assert "Private staff reason" not in str(entry.payload)
    assert "private@kapo.invalid" not in str(entry.payload)
""",
        tmp_path,
    )
