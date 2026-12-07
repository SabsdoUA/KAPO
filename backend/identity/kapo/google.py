"""Google authorization code exchange and signed ID token verification."""

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import timedelta
from secrets import token_urlsafe
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import urlopen

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

GOOGLE_ISSUER = "https://accounts.google.com"


def challenge(verifier):
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )


def authorization(state, nonce, verifier):
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
        {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "response_type": "code",
            "redirect_uri": os.environ["GOOGLE_REDIRECT_URI"],
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge(verifier),
            "code_challenge_method": "S256",
            # Always show Google's account chooser, even with an active browser
            # session, so the user can pick or add the account they mean to use.
            "prompt": "select_account",
        }
    )


def decode_segment(value):
    return json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))


def verify_signature(key, signed, signature):
    def raw(value):
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    numbers = rsa.RSAPublicNumbers(
        int.from_bytes(raw(key["e"]), "big"), int.from_bytes(raw(key["n"]), "big")
    )
    try:
        numbers.public_key().verify(
            raw(signature), signed.encode("ascii"), padding.PKCS1v15(), hashes.SHA256()
        )
    except InvalidSignature as error:
        raise ValueError("signature") from error


def validate(token, nonce, keys):
    if not isinstance(token, str) or len(token) > 16384 or not isinstance(keys, list):
        raise ValueError("token")
    header, payload, signature = token.split(".")
    meta = decode_segment(header)
    if not isinstance(meta, dict) or meta.get("alg") != "RS256" or not meta.get("kid"):
        raise ValueError("algorithm")
    key = next(
        (
            k
            for k in keys
            if isinstance(k, dict)
            and k.get("kid") == meta["kid"]
            and k.get("kty") == "RSA"
            and k.get("alg", "RS256") == "RS256"
            and k.get("use", "sig") == "sig"
        ),
        None,
    )
    if not key:
        raise ValueError("key")
    verify_signature(key, header + "." + payload, signature)
    claims = decode_segment(payload)
    if not isinstance(claims, dict):
        raise ValueError("claims")
    client = os.environ["GOOGLE_CLIENT_ID"]
    now = time.time()
    if not (
        claims.get("iss") in (GOOGLE_ISSUER, "accounts.google.com")
        and claims.get("aud") == client
        and claims.get("azp", client) == client
        and type(claims.get("iat")) is int
        and claims["iat"] <= now + 60
        and type(claims.get("exp")) is int
        and claims["exp"] > now
        and type(claims.get("nbf", 0)) is int
        and claims.get("nbf", 0) <= now
        and claims.get("nonce") == nonce
        and isinstance(claims.get("sub"), str)
        and 0 < len(claims["sub"]) <= 255
        and claims.get("email_verified") is True
        and isinstance(claims.get("email"), str)
        and "@" in claims["email"]
    ):
        raise ValueError("claims")
    address = claims["email"].strip().casefold()
    try:
        validate_email(address)
    except ValidationError:
        raise ValueError("email") from None
    return claims["sub"], address, claims


def exchange(code, verifier, nonce):
    data = urlencode(
        {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": os.environ["GOOGLE_REDIRECT_URI"],
        }
    ).encode()
    with urlopen("https://oauth2.googleapis.com/token", data=data, timeout=10) as response:
        token = json.load(response)["id_token"]
    with urlopen("https://www.googleapis.com/oauth2/v3/certs", timeout=10) as response:
        keys = json.load(response)["keys"]
    return validate(token, nonce, keys)


@dataclass(frozen=True, slots=True)
class FlowStart:
    authorization_url: str
    binding: str


def safe_return_path(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 1024:
        raise ValueError("Invalid return path")
    for candidate in (value, unquote(value)):
        if (
            not candidate.startswith("/")
            or candidate.startswith("//")
            or "\\" in candidate
            or any(ord(character) < 32 or ord(character) == 127 for character in candidate)
            or urlsplit(candidate).netloc
        ):
            raise ValueError("Invalid return path")
    return value


def _flow_secret(flow_id, purpose):
    from django.utils.crypto import salted_hmac

    return salted_hmac("kapo.google.flow." + purpose, str(flow_id), algorithm="sha256").hexdigest()


def _recent_session(session):
    from django.utils import timezone

    return bool(session and session.last_auth_at >= timezone.now() - timedelta(minutes=10))


def start_flow(purpose, return_path, session_token=""):
    """Create a browser-bound OAuth attempt, optionally for explicit account linking."""
    from django.utils import timezone
    from kapo_support.http import ApiProblem

    from .accounts import _digest, session_record
    from .models import GoogleFlow

    try:
        destination = safe_return_path(return_path)
    except ValueError as error:
        raise ApiProblem(400, "INVALID_RETURN_PATH", "Choose a local return path.") from error
    user_id = None
    if purpose == "link":
        session = session_record(session_token)
        if session is None or not _recent_session(session):
            raise ApiProblem(401, "RECENT_AUTH_REQUIRED", "Sign in again to link your account.")
        user_id = session.user_id
    elif purpose != "login":
        raise ApiProblem(400, "INVALID_AUTH_PURPOSE", "Choose sign-in or linking.")
    state, binding = token_urlsafe(32), token_urlsafe(32)
    flow = GoogleFlow.objects.create(
        state_hash=_digest(state),
        binding_hash=_digest(binding),
        return_path=destination,
        link_user_id=user_id,
        expires_at=timezone.now() + timedelta(minutes=10),
    )
    return FlowStart(
        authorization(state, _flow_secret(flow.pk, "nonce"), _flow_secret(flow.pk, "pkce")),
        binding,
    )


def complete_flow(code, state, binding, session_token="", *, exchange_code=None):
    """Consume an OAuth attempt once and trust the validated provider subject only."""
    from django.db import IntegrityError, transaction
    from django.utils import timezone
    from kapo_support.http import ApiProblem

    from .accounts import _digest, new_session, session_record
    from .models import ExternalIdentity, GoogleFlow, PrivacyPreferences, Status, User

    if not code or not 1 <= len(state) <= 128 or not 1 <= len(binding) <= 128:
        raise ApiProblem(400, "INVALID_GOOGLE_FLOW", "Start Google sign-in again.")
    with transaction.atomic():
        flow = (
            GoogleFlow.objects.select_for_update()
            .filter(
                state_hash=_digest(state),
                binding_hash=_digest(binding),
                expires_at__gt=timezone.now(),
                used_at__isnull=True,
            )
            .first()
        )
        if flow is None:
            raise ApiProblem(400, "INVALID_GOOGLE_FLOW", "Start Google sign-in again.")
        if flow.link_user_id is not None:
            session = session_record(session_token)
            if (
                session is None
                or session.user_id != flow.link_user_id
                or not _recent_session(session)
            ):
                raise ApiProblem(401, "RECENT_AUTH_REQUIRED", "Sign in again to link your account.")
        flow.used_at = timezone.now()
        flow.save(update_fields=["used_at"])
    try:
        subject, email, _claims = (exchange_code or exchange)(
            code, _flow_secret(flow.pk, "pkce"), _flow_secret(flow.pk, "nonce")
        )
    except (KeyError, ValueError, OSError) as error:
        raise ApiProblem(
            401, "GOOGLE_AUTH_FAILED", "Google sign-in could not be verified."
        ) from error

    try:
        with transaction.atomic():
            linked = ExternalIdentity.objects.filter(issuer=GOOGLE_ISSUER, subject=subject).first()
            if flow.link_user_id is not None:
                user = User.objects.select_for_update().get(pk=flow.link_user_id)
                session = session_record(session_token)
                if session is None or session.user_id != user.pk or not _recent_session(session):
                    raise ApiProblem(
                        401, "RECENT_AUTH_REQUIRED", "Sign in again to link your account."
                    )
                if linked is not None and linked.user_id != user.pk:
                    raise ApiProblem(409, "GOOGLE_LINK_CONFLICT", "This identity cannot be linked.")
            elif linked is not None:
                user = User.objects.select_for_update().get(pk=linked.user_id)
            else:
                if User.objects.filter(email=email).exists():
                    raise ApiProblem(409, "GOOGLE_LINK_REQUIRED", "Sign in first to link Google.")
                user = User.objects.create(email=email, email_verified_at=timezone.now())
                PrivacyPreferences.objects.create(user=user)
            if user.status == Status.CLOSED:
                raise ApiProblem(401, "GOOGLE_AUTH_FAILED", "Google sign-in could not be verified.")
            if linked is None:
                ExternalIdentity.objects.create(issuer=GOOGLE_ISSUER, subject=subject, user=user)
            return new_session(user), flow.return_path
    except IntegrityError as error:
        raise ApiProblem(409, "GOOGLE_LINK_CONFLICT", "Start sign-in again.") from error
