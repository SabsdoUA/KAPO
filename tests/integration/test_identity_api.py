"""Exercise the Identity bindings against isolated test settings."""

from test_identity_models import run_identity_probe


def test_private_profile_bound_to_owner_and_revision(tmp_path):
    run_identity_probe(
        """
from io import BytesIO
from django.test import Client, override_settings
from PIL import Image
from kapo.models import User
from kapo_support.auth import sign_context

client = Client()
key = "profile-gateway-fixture-signing-key"
owner = User.objects.create(email="owner@kapo.invalid")
other = User.objects.create(email="other@kapo.invalid")
profile = "/api/v1/me/profile"
avatar = profile + "/avatar"

def headers(user, revision=None):
    result = {"X-Kapo-Context": sign_context(
        key=key, issuer="gateway", audience="identity", actor=user.pk
    )}
    if revision is not None:
        result["If-Match"] = str(revision)
    return result

with override_settings(ROOT_URLCONF="kapo.urls", IDENTITY_CALLER_KEYS={"gateway": key}):
    assert client.get(profile).status_code == 401
    first = client.get(profile, headers=headers(owner))
    assert first["Cache-Control"] == "no-store"
    baseline = first.json()
    update = {
        k: v for k, v in baseline.items() if k not in {"email", "avatar_url"}
    }
    update.update(username="Unique.Owner", shipping_address="Private street 14")
    assert client.patch(profile, update, content_type="application/json",
                        headers=headers(owner)).status_code == 200
    assert client.patch(profile, update, content_type="application/json",
                        headers=headers(owner)).status_code == 409
    assert client.get(profile, headers=headers(other)).json()["shipping_address"] == ""
    update["username"] = "unique.owner"
    conflict = client.patch(
        profile, update, content_type="application/json", headers=headers(other)
    )
    assert conflict.status_code == 409 and conflict.json()["code"] == "taken"
    content = BytesIO()
    Image.new("RGB", (8, 8)).save(content, format="PNG")
    uploaded = client.put(avatar, content.getvalue(), content_type="image/png",
                          headers=headers(owner, 2))
    assert uploaded.status_code == 200
    assert uploaded.json()["avatar_url"] == avatar + "?v=3"
    assert client.get(avatar, headers=headers(other)).status_code == 404
    image = client.get(avatar, headers=headers(owner))
    assert image.status_code == 200 and Image.open(BytesIO(image.content)).format == "JPEG"
    assert image["X-Content-Type-Options"] == "nosniff"
    assert client.head(avatar, headers=headers(owner)).content == b""
    account = client.get("/api/v1/me", headers=headers(owner)).json()
    assert account["username"] == "Unique.Owner" and account["avatar_url"] == avatar + "?v=3"
    assert "shipping_address" not in account
    assert client.delete(avatar, headers=headers(owner, 2)).status_code == 409
    assert client.delete(avatar, headers=headers(owner, 3)).json()["avatar_url"] is None
    assert client.get(avatar, headers=headers(owner)).status_code == 404
""",
        tmp_path,
    )


def test_account_mail_is_private_acknowledged_and_suppressed_after_use(tmp_path):
    run_identity_probe(
        """
import json
from django.test import RequestFactory, override_settings
from kapo import accounts
from kapo.api import accounts as api
from kapo_support.auth import sign_context

factory = RequestFactory()
keys = {
    "gateway": "gateway-fixture-signing-key-for-identity",
    "notifications": "notifications-fixture-signing-key-for-identity",
}

def request(method, issuer=None):
    headers = {}
    if issuer:
        headers["X-Kapo-Context"] = sign_context(
            issuer=issuer, audience="identity", key=keys[issuer]
        )
    return factory.generic(method, "/", headers=headers)

with override_settings(IDENTITY_CALLER_KEYS=keys, KAPO_PUBLIC_ORIGIN="https://kapo.invalid"):
    accounts.register(
        "worker-mail@kapo.invalid", "disposable fixture password", "en", client_scope="worker"
    )
    assert api.next_account_mail(request("GET")).status_code == 401
    assert api.next_account_mail(request("GET", "gateway")).status_code == 403
    response = api.next_account_mail(request("GET", "notifications"))
    assert response["Cache-Control"] == "no-store"
    intent = json.loads(response.content)
    assert set(intent) == {"id", "user_id", "kind", "recipient", "locale"}
    assert intent["kind"] == "verification"
    assert intent["locale"] == "en"
    mail_id = intent["id"]
    assert api.account_mail_context(request("GET", "gateway"), mail_id).status_code == 403
    assert api.acknowledge_account_mail(request("POST", "gateway"), mail_id).status_code == 403
    for _ in range(2):
        assert api.acknowledge_account_mail(
            request("POST", "notifications"), mail_id
        ).status_code == 204
    assert api.next_account_mail(request("GET", "notifications")).status_code == 204
    context = api.account_mail_context(request("GET", "notifications"), mail_id)
    assert context["Cache-Control"] == "no-store"
    link = json.loads(context.content)["link"]
    assert link.startswith("https://kapo.invalid/verify-email#token=")
    accounts.verify_email(link.split("#token=")[1], client_scope="worker")
    assert api.account_mail_context(
        request("GET", "notifications"), mail_id
    ).status_code == 410
""",
        tmp_path,
    )


def test_identity_routes_enforce_caller_owner_and_service_dependencies(tmp_path):
    run_identity_probe(
        """
import json
from base64 import b64encode
from unittest.mock import patch
from uuid import uuid4
from django.test import RequestFactory, override_settings
from kapo import accounts
from kapo.api import accounts as api
from kapo.models import AccountMail, IdentityEvidence, ProfileVerification
from kapo_support.auth import CSRF_COOKIE, SESSION_COOKIE, sign_context

key = "gateway-fixture-signing-key-for-identity"
csrf_key = "gateway-fixture-browser-csrf-for-identity"
factory = RequestFactory()

def request(method, body=None, actor=None, authenticated=True, path="/"):
    headers = {}
    if authenticated:
        headers["X-Kapo-Context"] = sign_context(
            key=key, issuer="gateway", audience="identity", actor=actor
        )
    return factory.generic(
        method, path, data=json.dumps(body) if body is not None else "",
        content_type="application/json", headers=headers,
    )


address = "identity-test@kapo.invalid"
password = "local fixture password"
with override_settings(IDENTITY_CALLER_KEYS={"gateway": key}, IDENTITY_BROWSER_CSRF_KEY=csrf_key):
    assert api.account(request("GET", authenticated=False)).status_code == 401
    body = {"email": address, "password": password, "locale": "en"}
    first = api.register(request("POST", body))
    replay = api.register(request("POST", body))
    assert first.status_code == replay.status_code == 202 and first.content == replay.content
    mail = AccountMail.objects.select_related("challenge").get()
    link = api.pending_account_mail(mail, "https://kapo.invalid")["link"]
    verify = api.verify_email(request("POST", {"token": link.split("#token=")[1]}))
    assert verify.status_code == 200
    response = api.login(request("POST", {"email": address, "password": password}))
    assert response.status_code == 200
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        cookie = response.cookies[name]
        assert int(cookie["max-age"]) == 7 * 86400
        assert cookie["secure"] and cookie["samesite"] == "Lax"
    assert response.cookies[SESSION_COOKIE]["httponly"]
    token = response.cookies[SESSION_COOKIE].value
    resolution = accounts.resolve_session(token)
    actor = resolution.actor
    resolved = api.resolve(request("POST", {"session_token": token}))
    assert json.loads(resolved.content)["actor"] == str(actor)
    account = api.account(request("GET", actor=actor))
    assert account.status_code == 200
    assert json.loads(account.content)["preferences"]["theme"] == "dark"
    changed = api.preferences(request("PATCH", {"conversation_opt_in": True}, actor))
    assert changed.status_code == 428
    claim = {
        "actor": "00000000-0000-4000-8000-000000000001", "action": "search.refine", "resource": {},
    }
    assert api.authorize(request("POST", claim, actor)).status_code == 403
    assert api.public_profile(request("GET"), user_id=actor).status_code == 503
    with patch.object(api, "reputation_for", return_value={
        "review_count": 2, "completed_sales": 3
    }):
        profile = json.loads(api.public_profile(request("GET"), user_id=actor).content)
        assert profile["reputation"]["completed_sales"] == 3
        assert "email" not in profile
    synthetic = b"synthetic evidence content"
    upload = factory.generic("POST", "/", synthetic, content_type="application/octet-stream",
        headers={"X-Kapo-Context": sign_context(
            key=key, issuer="gateway", audience="identity", actor=actor,
        )},
    )
    with override_settings(IDENTITY_EVIDENCE_KEY=b64encode(b"e" * 32).decode()):
        response = api.upload_evidence(upload)
    assert response.status_code == 201
    reference = json.loads(response.content)["id"]
    stored = IdentityEvidence.objects.get(pk=reference)
    assert synthetic not in bytes(stored.content)
    evidence = {"kind": "identity", "evidence_refs": [reference]}

    def submit(who, operation):
        req = request("POST", evidence, who)
        req.META["HTTP_IDEMPOTENCY_KEY"] = operation
        return api.profile_verification(req)

    assert submit(uuid4(), "other-owner").status_code == 403
    assert submit(actor, "verification").status_code == 201
    assert submit(actor, "verification").status_code == 200
    assert submit(actor, "second-verification").status_code == 403
    assert ProfileVerification.objects.count() == 1
    logout_request = request("POST", actor=actor)
    logout_request.COOKIES[SESSION_COOKIE] = token
    assert api.logout(logout_request).status_code == 204
    assert accounts.resolve_session(token).actor is None
""",
        tmp_path,
    )


def test_seed_roles_are_local_and_repeatable(tmp_path):
    run_identity_probe(
        """
import os
import json
from io import StringIO
from unittest.mock import patch
from django.conf import settings
from django.core.management.base import CommandError
from django.db import connection
from kapo.management.commands.seed_identity import Command
from kapo.models import StaffGrant, User
from kapo.privacy import authorize

cmd = Command()
try:
    cmd.handle()
except CommandError:
    pass
else:
    raise AssertionError("Seeding accepted an unsafe target")
connection.ensure_connection()
target = {"HOST": "postgres", "NAME": "identity_db", "USER": "identity"}
with patch.dict(os.environ, {"APP_ENV": "test", "PROVIDER_MODE": "fake"}):
    with patch.dict(settings.DATABASES["default"], target):
        output = StringIO()
        cmd.stdout._out = output
        cmd.handle()
        credentials = json.loads(output.getvalue())
        assert len(credentials) == 6
        assert all(row["password"] for row in credentials)
        output.seek(0)
        output.truncate()
        cmd.handle()
        assert json.loads(output.getvalue()) == []
assert User.objects.count() == 6
moderator = User.objects.get(email="moderator@kapo.invalid")
limited = User.objects.get(email="restricted@kapo.invalid")
assert StaffGrant.objects.filter(user=moderator, action_scope="ops.users.restrict").exists()
assert not authorize(limited.pk, "listings.publish")["allowed"]
""",
        tmp_path,
    )


def test_unconfigured_google_returns_a_safe_service_error(tmp_path):
    run_identity_probe(
        """
import os
from unittest.mock import patch
from django.test import RequestFactory, override_settings
from kapo.api.accounts import google_start
from kapo.models import GoogleFlow
from kapo_support.auth import sign_context

key = "gateway-fixture-key-for-unconfigured-google"
request = RequestFactory().get("/api/v1/auth/google/start?purpose=login", headers={
    "X-Kapo-Context": sign_context(key=key, issuer="gateway", audience="identity"),
})
with override_settings(IDENTITY_CALLER_KEYS={"gateway": key}), patch.dict(os.environ, {
    "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "GOOGLE_REDIRECT_URI": "",
}):
    response = google_start(request)
    assert response.status_code == 503
    assert b'GOOGLE_UNAVAILABLE' in response.content
    assert response["Cache-Control"] == "no-store"
    assert not GoogleFlow.objects.exists()
""",
        tmp_path,
    )
