"""Identity-owned commands for password accounts, challenges and revocable sessions."""

from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.crypto import salted_hmac
from kapo_support.auth import SessionResolution, SessionState
from kapo_support.http import ApiProblem

from .models import (
    AccountMail,
    AuthThrottle,
    Language,
    PrivacyPreferences,
    Purpose,
    Session,
    Status,
    User,
    VerificationChallenge,
    normalized_email,
)


@dataclass(frozen=True, slots=True)
class Login:
    user_id: UUID
    locale: str
    token: str


def _digest(secret: str) -> str:
    return sha256(secret.encode()).hexdigest()


def _throttle(action: str, client_scope: str, address: str = "") -> None:
    """Use a trusted calling scope, with both client and account-level counters."""
    now = timezone.now()
    window = timedelta(minutes=15)
    limits = [(f"{action}:client:{client_scope}", 30)]
    if address:
        limits.append((f"{action}:account:{address}", 8))
    denied = False
    with transaction.atomic():
        for scope, maximum in sorted(limits):
            key = salted_hmac("kapo.auth.throttle.v1", scope, algorithm="sha256").hexdigest()
            row, _ = AuthThrottle.objects.select_for_update().get_or_create(
                pk=key, defaults={"window_start": now}
            )
            if row.window_start <= now - window:
                row.window_start, row.attempts = now, 0
            if row.attempts >= maximum:
                denied = True
                continue
            row.attempts += 1
            row.save(update_fields=["window_start", "attempts"])
    if denied:
        raise ApiProblem(429, "AUTH_RATE_LIMIT", "Try again later.", retryable=True)


def _password(password: str) -> str:
    if not 12 <= len(password) <= 256:
        raise ApiProblem(422, "INVALID_PASSWORD", "Use a password between 12 and 256 characters.")
    return make_password(password)


def _email(address: str) -> str:
    try:
        return normalized_email(address)
    except ValidationError as error:
        raise ApiProblem(422, "INVALID_EMAIL", "Enter a valid email address.") from error


def challenge_token(challenge: VerificationChallenge) -> str:
    """Used only within Identity to build a verification or recovery link."""
    return salted_hmac(
        "kapo.identity.challenge.v1", f"{challenge.purpose}:{challenge.pk}", algorithm="sha256"
    ).hexdigest()


def _issue(user: User, purpose: Purpose) -> None:
    challenge = VerificationChallenge(
        user=user,
        purpose=purpose,
        expires_at=timezone.now() + timedelta(hours=24 if purpose == Purpose.VERIFY_EMAIL else 1),
    )
    challenge.token_hash = _digest(challenge_token(challenge))
    challenge.save(force_insert=True)
    AccountMail.objects.create(challenge=challenge)


def register(address: str, password: str, locale: str, *, client_scope: str) -> None:
    address = _email(address)
    _throttle("register", client_scope, address)
    if locale not in Language.values:
        raise ApiProblem(422, "INVALID_LOCALE", "Choose Slovak or English.")
    password_hash = _password(password)
    with transaction.atomic():
        if User.objects.filter(email=address).exists():
            return
        try:
            with transaction.atomic():
                user = User.objects.create(
                    email=address, password_hash=password_hash, language=locale
                )
        except IntegrityError:
            if not User.objects.filter(email=address).exists():
                raise
            return
        PrivacyPreferences.objects.create(user=user)
        _issue(user, Purpose.VERIFY_EMAIL)


def request_recovery(address: str, *, client_scope: str) -> None:
    address = _email(address)
    _throttle("recover", client_scope, address)
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email=address).first()
        if user is None or user.status == Status.CLOSED:
            return
        # Always a reset link, even before verification: a password chosen by whoever
        # registered the address must not become valid when its owner proves it.
        _issue(user, Purpose.RECOVERY)


def resend_verification(address: str, *, client_scope: str) -> None:
    address = _email(address)
    _throttle("resend", client_scope, address)
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email=address).first()
        if user is None or user.status == Status.CLOSED or user.email_verified_at:
            return
        _issue(user, Purpose.VERIFY_EMAIL)


def _claim_challenge(token: str, purpose: Purpose) -> VerificationChallenge:
    token_hash = _digest(token[:256])
    now = timezone.now()
    route = VerificationChallenge.objects.filter(
        token_hash=token_hash, purpose=purpose, expires_at__gt=now, used_at__isnull=True
    )
    user_id = route.values_list("user_id", flat=True).first() if len(token) == 64 else None
    if user_id is not None:
        user = User.objects.select_for_update().get(pk=user_id)
        challenge = route.select_for_update().first()
        if challenge is not None and user.status != Status.CLOSED:
            VerificationChallenge.objects.filter(
                user=user, purpose=purpose, used_at__isnull=True
            ).update(used_at=now)
            challenge.attempts += 1
            challenge.save(update_fields=["attempts"])
            return challenge
    raise ApiProblem(400, "INVALID_CHALLENGE", "This link is invalid or has expired.")


def verify_email(token: str, *, client_scope: str) -> UUID:
    _throttle("verify", client_scope)
    with transaction.atomic():
        challenge = _claim_challenge(token, Purpose.VERIFY_EMAIL)
        User.objects.filter(pk=challenge.user_id, email_verified_at__isnull=True).update(
            email_verified_at=timezone.now()
        )
        return challenge.user_id


def reset_password(token: str, new_password: str, *, client_scope: str) -> UUID:
    _throttle("reset", client_scope)
    password_hash = _password(new_password)
    with transaction.atomic():
        challenge = _claim_challenge(token, Purpose.RECOVERY)
        # The link proves the address, so recovery also completes verification.
        User.objects.filter(pk=challenge.user_id).update(
            password_hash=password_hash,
            email_verified_at=Coalesce("email_verified_at", Value(timezone.now())),
        )
        Session.objects.filter(user_id=challenge.user_id, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        return challenge.user_id


def new_session(user: User) -> Login:
    token = token_urlsafe(32)
    now = timezone.now()
    Session.objects.create(
        user=user,
        token_hash=_digest(token),
        created_at=now,
        last_auth_at=now,
        expires_at=now + timedelta(days=7),
    )
    return Login(user.pk, user.language, token)


def login(address: str, password: str, *, client_scope: str) -> Login:
    address = _email(address)
    _throttle("login", client_scope, address)
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email=address).first()
        encoded = user.password_hash if user else None
        valid = check_password(password[:256], encoded or make_password(None))
        if (
            len(password) > 256
            or not valid
            or user is None
            or user.email_verified_at is None
            or user.status == Status.CLOSED
        ):
            raise ApiProblem(
                401, "AUTHENTICATION_FAILED", "Email or password could not be verified."
            )
        return new_session(user)


def session_record(token: str) -> Session | None:
    if not 1 <= len(token) <= 128:
        return None
    return (
        Session.objects.select_related("user")
        .filter(token_hash=_digest(token), expires_at__gt=timezone.now(), revoked_at__isnull=True)
        .exclude(user__status=Status.CLOSED)
        .first()
    )


def resolve_session(token: str) -> SessionResolution:
    if not token:
        return SessionResolution(SessionState.ABSENT)
    record = session_record(token)
    if record is None:
        return SessionResolution(SessionState.INVALID)
    return SessionResolution(SessionState.AUTHENTICATED, record.user_id)


def revoke_session(token: str) -> None:
    if 1 <= len(token) <= 128:
        Session.objects.filter(token_hash=_digest(token), revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
