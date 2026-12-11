"""HTTP bindings for the Identity-owned MVP account operations."""

import json
import os
from datetime import datetime
from functools import wraps
from uuid import UUID

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError, transaction
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    InvalidContext,
    browser_cookie,
    csrf_token,
    verify_context,
)
from kapo_support.http import ApiProblem, idempotency_conflict
from kapo_support.records import IdempotencyConflict, IdempotencyRecord, Outbox

from .. import accounts, google, privacy, profiles
from .. import evidence as private_evidence
from ..models import (
    AccountMail,
    IdentityEvidence,
    PrivacyPreferences,
    ProfileVerification,
    Purpose,
    Restriction,
    Status,
    User,
)
from ..reputation_client import reputation_for

FLOW_COOKIE = "__Host-kapo_google_flow"
CHALLENGE_NOTICE = "If the request can be completed, we will send an email."


def _api(*methods: str, internal: bool = False):
    def make(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            try:
                if request.method not in methods:
                    raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Unsupported request method.")
                caller = _context(request, internal=internal)
                response = view(request, caller, *args, **kwargs)
            except ApiProblem as error:
                response = error.response()
            except OperationalError:
                response = ApiProblem(
                    503,
                    "IDENTITY_UNAVAILABLE",
                    "Account service is temporarily unavailable.",
                    retryable=True,
                ).response()
            response["Cache-Control"] = "no-store"
            response["Referrer-Policy"] = "no-referrer"
            return response

        # This service accepts only requests signed by the trusted gateway or
        # named internal callers. Browser CSRF validation belongs to the gateway.
        return csrf_exempt(wrapped)

    return make


def _context(request, *, internal: bool):
    token = request.headers.get("X-Kapo-Context", "")
    keys = getattr(settings, "IDENTITY_CALLER_KEYS", {})
    for issuer, key in keys.items():
        if not internal and issuer != "gateway":
            continue
        try:
            return verify_context(token, issuer=issuer, audience="identity", key=key)
        except InvalidContext:
            continue
    raise ApiProblem(401, "UNTRUSTED_CALLER", "Request authentication is required.")


def _actor(context) -> UUID:
    if context.actor is None:
        raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
    return context.actor


def _body(request, required=(), optional=()):
    if request.content_type != "application/json":
        raise ApiProblem(400, "INVALID_REQUEST", "Send a JSON request.")
    try:
        raw = request.body
        if len(raw) > 65536:
            raise ValueError
        body = json.loads(raw)
    except (ValueError, RequestDataTooBig) as error:
        raise ApiProblem(400, "INVALID_REQUEST", "Send a valid JSON object.") from error
    if (
        not isinstance(body, dict)
        or set(required) - body.keys()
        or body.keys() - set(required) - set(optional)
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the required fields.")
    return body


def _text(body, key, *, maximum=1024):
    value = body.get(key)
    if not isinstance(value, str) or not 1 <= len(value) <= maximum:
        raise ApiProblem(422, "INVALID_FIELDS", "Check the required fields.")
    return value


def _scope(request, caller):
    return caller.client_scope or request.META.get("REMOTE_ADDR", "unknown-peer")


def _browser_key():
    csrf_key = getattr(settings, "IDENTITY_BROWSER_CSRF_KEY", "")
    if len(csrf_key) < 32:
        raise ApiProblem(503, "IDENTITY_UNAVAILABLE", "Account service is temporarily unavailable.")
    return csrf_key


def _send_session(response, login):
    response.cookies.load(browser_cookie(SESSION_COOKIE, login.token, max_age=7 * 86400))
    response.cookies.load(
        browser_cookie(CSRF_COOKIE, csrf_token(login.token, key=_browser_key()), max_age=7 * 86400)
    )
    return response


@_api("POST")
def register(request, caller):
    body = _body(request, ("email", "password", "locale"))
    accounts.register(
        _text(body, "email", maximum=254),
        _text(body, "password", maximum=256),
        _text(body, "locale", maximum=2),
        client_scope=_scope(request, caller),
    )
    return JsonResponse({"message": CHALLENGE_NOTICE}, status=202)


@_api("POST")
def verify_email(request, caller):
    body = _body(request, ("token",))
    accounts.verify_email(_text(body, "token"), client_scope=_scope(request, caller))
    return JsonResponse({"status": "verified"})


@_api("POST")
def login(request, caller):
    body = _body(request, ("email", "password"))
    _browser_key()
    result = accounts.login(
        _text(body, "email", maximum=254),
        _text(body, "password", maximum=256),
        client_scope=_scope(request, caller),
    )
    return _send_session(JsonResponse({"user_id": result.user_id, "locale": result.locale}), result)


@_api("POST")
def logout(request, caller):
    actor = _actor(caller)
    token = request.COOKIES.get(SESSION_COOKIE, "")
    session = accounts.session_record(token)
    if session is not None and session.user_id == actor:
        accounts.revoke_session(token)
    response = HttpResponse(status=204)
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.cookies.load(browser_cookie(name, "", max_age=0))
    return response


@_api("POST")
def recovery(request, caller):
    body = _body(request, ("email",))
    accounts.request_recovery(
        _text(body, "email", maximum=254), client_scope=_scope(request, caller)
    )
    return JsonResponse({"message": CHALLENGE_NOTICE}, status=202)


@_api("POST")
def resend_verification(request, caller):
    body = _body(request, ("email",))
    accounts.resend_verification(
        _text(body, "email", maximum=254), client_scope=_scope(request, caller)
    )
    return JsonResponse({"message": CHALLENGE_NOTICE}, status=202)


@_api("POST")
def reset_password(request, caller):
    body = _body(request, ("token", "new_password"))
    accounts.reset_password(
        _text(body, "token"),
        _text(body, "new_password", maximum=256),
        client_scope=_scope(request, caller),
    )
    return JsonResponse({"message": "Your password has been updated."})


@_api("GET")
def google_start(request, _caller):
    if not all(
        os.environ.get(name, "").strip()
        for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI")
    ):
        raise ApiProblem(503, "GOOGLE_UNAVAILABLE", "Google sign-in is temporarily unavailable.")
    flow = google.start_flow(
        request.GET.get("purpose", ""),
        request.GET.get("return_path", "/"),
        request.COOKIES.get(SESSION_COOKIE, ""),
    )
    response = HttpResponseRedirect(flow.authorization_url)
    response.set_cookie(
        FLOW_COOKIE, flow.binding, path="/", max_age=600, secure=True, httponly=True, samesite="Lax"
    )
    return response


@_api("GET")
def google_callback(request, _caller):
    _browser_key()
    try:
        result, destination = google.complete_flow(
            request.GET.get("code", ""),
            request.GET.get("state", ""),
            request.COOKIES.get(FLOW_COOKIE, ""),
            request.COOKIES.get(SESSION_COOKIE, ""),
        )
    except ApiProblem as error:
        if error.body["code"] != "GOOGLE_LINK_REQUIRED":
            raise
        response = JsonResponse({"status": "ownership_link_required"})
    else:
        response = _send_session(
            JsonResponse({"status": "signed_in", "return_path": destination}), result
        )
    response.delete_cookie(FLOW_COOKIE, path="/", samesite="Lax")
    return response


@_api("GET")
def account(request, caller):
    user = User.objects.filter(pk=_actor(caller)).first()
    if user is None:
        raise ApiProblem(404, "NOT_FOUND", "Account not found.")
    prefs = PrivacyPreferences.objects.filter(user=user).first() or PrivacyPreferences(user=user)
    display = profiles.account_display(user.pk, user.email)
    return JsonResponse(
        {
            **display,
            "id": user.pk,
            "email": user.email,
            "status": user.status,
            "email_verified_at": user.email_verified_at,
            "preferences": {
                "locale": user.language,
                "theme": prefs.theme,
                "version": prefs.version,
                "personalization_enabled": prefs.personalization_enabled,
                "conversation_opt_in": prefs.conversation_opt_in,
            },
            "restrictions": privacy.authorize(user.pk, "account.read")["restrictions"],
        }
    )


@_api("GET", "PATCH")
def private_profile(request, caller):
    return profiles.private_profile(request, _actor(caller))


@_api("GET", "HEAD", "PUT", "DELETE")
def private_avatar(request, caller):
    return profiles.private_avatar(request, _actor(caller))


@_api("PATCH")
def preferences(request, caller):
    actor = _actor(caller)
    body = _body(
        request, optional=("locale", "theme", "personalization_enabled", "conversation_opt_in")
    )
    version = privacy.update_preferences(actor, request.headers.get("If-Match"), body)
    return JsonResponse({"version": version})


def _history_result(operation):
    return {
        "id": operation,
        "state": "pending",
        "retryable": True,
        "status_url": f"/api/v1/me/recommendation-history/{operation}",
    }


@_api("DELETE")
def clear_history(request, caller):
    return JsonResponse(
        _history_result(privacy.clear_recommendation_history(_actor(caller))), status=202
    )


@_api("GET")
def history_status(request, caller, operation):
    exists = Outbox.objects.filter(
        event_id=operation,
        aggregate_id=_actor(caller),
        type="identity.consent_changed",
        payload__data__purpose=privacy.HISTORY_PURPOSE,
    ).exists()
    if not exists:
        raise ApiProblem(404, "NOT_FOUND", "Operation not found.")
    return JsonResponse(_history_result(operation))


@_api("GET")
def public_profile(request, _caller, user_id):
    user = User.objects.filter(pk=user_id).exclude(status="closed").first()
    if user is None:
        raise ApiProblem(404, "NOT_FOUND", "Profile not found.")
    reputation = reputation_for(user.pk)
    verified = ProfileVerification.objects.filter(
        user=user, kind="identity", status="verified"
    ).exists()
    return JsonResponse(
        {
            "id": user.pk,
            "registered_at": user.created_at,
            "verification_status": "verified" if verified else "unverified",
            "reputation": reputation,
        }
    )


@_api("POST")
def upload_evidence(request, caller):
    actor = _actor(caller)
    if request.content_type != "application/octet-stream":
        raise ApiProblem(400, "INVALID_EVIDENCE", "Upload evidence as a private binary document.")
    try:
        content = request.read(private_evidence.MAX_BYTES + 1)
    except OSError as error:
        raise ApiProblem(
            400, "INVALID_EVIDENCE", "The evidence upload could not be read."
        ) from error
    return JsonResponse({"id": private_evidence.store(actor, content)}, status=201)


@_api("POST")
def profile_verification(request, caller):
    actor = _actor(caller)
    body = _body(request, ("kind", "evidence_refs"))
    evidence = body["evidence_refs"]
    if (
        body["kind"] != "identity"
        or not isinstance(evidence, list)
        or not 1 <= len(evidence) <= 10
        or any(not isinstance(ref, str) or not 1 <= len(ref) <= 255 for ref in evidence)
    ):
        raise ApiProblem(422, "INVALID_EVIDENCE", "Provide private identity evidence references.")
    try:
        references = {UUID(ref) for ref in evidence}
    except ValueError as error:
        raise ApiProblem(422, "INVALID_EVIDENCE", "Provide private evidence references.") from error
    if len(references) != len(evidence):
        raise ApiProblem(422, "INVALID_EVIDENCE", "Each evidence reference must be distinct.")
    key = request.headers.get("Idempotency-Key")
    if not key or len(key) > 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    with transaction.atomic():
        try:
            command, created = IdempotencyRecord.claim(
                actor=actor, route="identity.profile_verification", key=key, body=body
            )
        except IdempotencyConflict as error:
            raise idempotency_conflict() from error
        if created:
            owned = list(
                IdentityEvidence.objects.select_for_update()
                .filter(pk__in=references, owner_id=actor, verification__isnull=True)
                .order_by("pk")
                .values_list("pk", flat=True)
            )
            if len(owned) != len(references):
                raise ApiProblem(
                    403, "EVIDENCE_NOT_OWNED", "The evidence is unavailable to this account."
                )
            record = ProfileVerification.objects.create(
                user_id=actor, kind="identity", evidence_refs=[str(ref) for ref in owned]
            )
            IdentityEvidence.objects.filter(pk__in=owned).update(verification=record)
            command.result_ref = record.pk
            command.state = "succeeded"
            command.save(update_fields=["result_ref", "state"])
    return JsonResponse({"status": "pending"}, status=201 if created else 200)


@_api("POST")
def restrict_user(request, caller, user_id):
    staff = _actor(caller)
    body = _body(request, ("scope", "reason", "expiry"))
    key = request.headers.get("Idempotency-Key")
    if not key or len(key) > 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    expires = None
    if body["expiry"] is not None:
        try:
            expires = datetime.fromisoformat(_text(body, "expiry", maximum=40))
        except ValueError as error:
            raise ApiProblem(422, "INVALID_RESTRICTION", "Choose a valid end time.") from error
    if not privacy.authorize(staff, "ops.users.restrict")["allowed"]:
        raise ApiProblem(403, "NOT_AUTHORIZED", "This action requires a staff grant.")
    with transaction.atomic():
        try:
            command, created = IdempotencyRecord.claim(
                actor=staff,
                route="identity.restrict_user",
                key=key,
                body={**body, "target": str(user_id)},
            )
        except IdempotencyConflict as error:
            raise idempotency_conflict() from error
        if created:
            command.result_ref = privacy.restrict(
                staff,
                user_id,
                _text(body, "scope", maximum=100),
                _text(body, "reason", maximum=500),
                expires,
            )
            command.state = "succeeded"
            command.save(update_fields=["result_ref", "state"])
        restriction = Restriction.objects.get(pk=command.result_ref)
    return JsonResponse(
        {
            "id": restriction.pk,
            "scope": restriction.action_scope,
            "effective_from": restriction.effective_from,
            "effective_until": restriction.effective_until,
        },
        status=201 if created else 200,
    )


@_api("POST", internal=True)
def authorize(request, caller):
    body = _body(request, ("actor", "action", "resource"))
    actor = _actor(caller)
    if body["actor"] != str(actor):
        raise ApiProblem(403, "ACTOR_MISMATCH", "The acting account could not be verified.")
    if not isinstance(body["resource"], dict):
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a resource context.")
    action = _text(body, "action", maximum=100)
    if caller.issuer == "ai-search" and action not in {
        privacy.GLOBAL_PURPOSE,
        privacy.CONVERSATION_PURPOSE,
    }:
        raise ApiProblem(403, "NOT_AUTHORIZED", "This service cannot authorize that action.")
    return JsonResponse(privacy.authorize(actor, action))


@_api("POST", internal=True)
def display_names(request, caller):
    """Public handles of order and chat participants; no contact data."""
    if caller.issuer not in {"commerce", "messaging"} or caller.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Commerce or Messaging authorization is required.")
    body = _body(request, ("user_ids",))
    ids = body["user_ids"]
    if not isinstance(ids, list) or not 1 <= len(ids) <= 20:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide one to twenty account IDs.")
    try:
        wanted = {UUID(str(value)) for value in ids}
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide valid account IDs.") from None
    names = {}
    for user in User.objects.filter(pk__in=wanted).exclude(status=Status.CLOSED):
        names[str(user.pk)] = profiles.account_display(user.pk, user.email)["username"]
    return JsonResponse({"names": names})


@_api("POST", internal=True)
def saved_match_recipient(request, caller):
    if caller.issuer != "notifications":
        raise ApiProblem(403, "NOT_AUTHORIZED", "Notifications authorization is required.")
    actor = _actor(caller)
    _body(request)
    user = User.objects.filter(
        pk=actor, status=Status.ACTIVE, email_verified_at__isnull=False
    ).first()
    return JsonResponse(
        {
            "recipient": user.email if user else None,
            "locale": user.language if user else None,
        }
    )


@_api("POST", internal=True)
def resolve(request, caller):
    if caller.issuer != "gateway":
        raise ApiProblem(403, "NOT_AUTHORIZED", "Only the gateway may resolve browser sessions.")
    body = _body(request, ("session_token",))
    resolution = accounts.resolve_session(_text(body, "session_token", maximum=128))
    return JsonResponse({"state": resolution.state, "actor": resolution.actor})


def _require_notification_worker(caller):
    if caller.issuer != "notifications" or caller.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Only Notifications may process these messages.")


def _active_mail():
    return (
        AccountMail.objects.select_related("challenge__user")
        .filter(challenge__used_at__isnull=True, challenge__expires_at__gt=timezone.now())
        .exclude(challenge__user__status=Status.CLOSED)
    )


@_api("GET", internal=True)
def next_account_mail(request, caller):
    _require_notification_worker(caller)
    mail = _active_mail().filter(forwarded_at__isnull=True).order_by("queued_at", "pk").first()
    if mail is None:
        return HttpResponse(status=204)
    challenge = mail.challenge
    return JsonResponse(
        {
            "id": mail.pk,
            "user_id": challenge.user_id,
            "kind": "verification" if challenge.purpose == Purpose.VERIFY_EMAIL else "recovery",
            "recipient": challenge.user.email,
            "locale": challenge.user.language,
        }
    )


@_api("POST", internal=True)
def acknowledge_account_mail(request, caller, mail_id):
    _require_notification_worker(caller)
    AccountMail.objects.filter(pk=mail_id, forwarded_at__isnull=True).update(
        forwarded_at=timezone.now()
    )
    return HttpResponse(status=204)


@_api("GET", internal=True)
def account_mail_context(request, caller, mail_id):
    _require_notification_worker(caller)
    mail = _active_mail().filter(pk=mail_id).first()
    if mail is None:
        return HttpResponse(status=410)
    try:
        context = pending_account_mail(mail, settings.KAPO_PUBLIC_ORIGIN)
    except ValueError:
        return HttpResponse(status=410)
    return JsonResponse(context)


def pending_account_mail(mail, public_origin: str) -> dict:
    """Build the private delivery context only when a worker is ready to submit."""
    challenge = mail.challenge
    if challenge.used_at is not None or challenge.expires_at <= timezone.now():
        raise ValueError("Account challenge is no longer valid")
    path = "/verify-email" if challenge.purpose == "verify_email" else "/reset-password"
    return {"link": f"{public_origin}{path}#token={accounts.challenge_token(challenge)}"}
