"""Signed guest identities and durable quota and provider-cost reservations."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address, ip_address
from secrets import token_urlsafe
from uuid import UUID

from django.core.signing import BadSignature, TimestampSigner
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from kapo_support.http import ApiProblem

from .models.usage import AccountUsage, GuestUsage, ModelBudget, NetworkAttempts, SearchReservation

GUEST_COOKIE_SALT = "kapo.search.guest-cookie.v1"
GUEST_COOKIE_AGE = 30 * 24 * 60 * 60
MAX_LEDGER_VALUE = 2**63 - 1


def _guest_signer(key: str) -> TimestampSigner:
    if len(key) < 32:
        raise ValueError("Guest signing requires an independent service key.")
    return TimestampSigner(key=key, salt=GUEST_COOKIE_SALT, fallback_keys=[])


def issue_guest_cookie(key: str) -> str:
    return _guest_signer(key).sign(token_urlsafe(32))


def guest_identity(cookie: str, key: str) -> str:
    try:
        token = _guest_signer(key).unsign(cookie, max_age=GUEST_COOKIE_AGE)
    except BadSignature:
        raise ApiProblem(401, "INVALID_GUEST_SESSION", "Start a new guest session.") from None
    return _hash("kapo.search.guest-hash.v1", token, key)


def _hash(salt: str, value: str, key: str) -> str:
    return salted_hmac(salt, value, secret=key, algorithm="sha256").hexdigest()


@dataclass(frozen=True)
class QuotaPolicy:
    daily_budget_micros: int
    guest_turns: int = 10
    account_turns: int = 100
    network_attempts: int = 30

    def __post_init__(self):
        limits = (
            self.daily_budget_micros,
            self.guest_turns,
            self.account_turns,
            self.network_attempts,
        )
        if any(type(limit) is not int or not 0 <= limit <= MAX_LEDGER_VALUE for limit in limits):
            raise ValueError("Quota policy requires nonnegative integer limits.")


def _quota_error(code: str, message: str, reset_at: datetime, *, guest=False):
    error = ApiProblem(429, code, message, retryable=True)
    error.body.update(remaining=0, reset_at=reset_at.isoformat())
    if guest:
        error.body["action"] = {"type": "sign_in"}
    return error


@transaction.atomic
def _charge_network_attempt(network_ip, key, start, limit, client_scope=None):
    if client_scope is None:
        address = ip_address(network_ip)
        if isinstance(address, IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        client_scope = str(address)
    network_hash = _hash("kapo.search.network-hash.v1", client_scope, key)
    usage, _ = NetworkAttempts.objects.select_for_update().get_or_create(
        network_hash=network_hash, window_start=start
    )
    if usage.attempts >= limit:
        raise _quota_error(
            "AI_RATE_LIMITED",
            "There have been too many search attempts.",
            start + timedelta(hours=1),
        )
    usage.attempts += 1
    usage.save(update_fields=["attempts"])


def reserve(
    *,
    policy: QuotaPolicy,
    network_ip: str,
    key: str,
    cost_ceiling_micros: int,
    guest_hash: str | None = None,
    user_id: UUID | None = None,
    now: datetime | None = None,
    client_scope: str | None = None,
    deadline_seconds: int = 45,
) -> UUID:
    if (user_id is None) == (not guest_hash):
        raise ValueError("Exactly one authenticated search actor is required.")
    if len(key) < 32:
        raise ValueError("Quota hashing requires a service key.")
    if type(cost_ceiling_micros) is not int or not 0 <= cost_ceiling_micros <= MAX_LEDGER_VALUE:
        raise ValueError("A nonnegative maximum cost is required.")
    current = (now or timezone.now()).astimezone(UTC)
    day = current.replace(hour=0, minute=0, second=0, microsecond=0)
    hour = current.replace(minute=0, second=0, microsecond=0)
    reset_at = day + timedelta(days=1)
    _charge_network_attempt(network_ip, key, hour, policy.network_attempts, client_scope)
    with transaction.atomic():
        if user_id is None:
            usage, _ = GuestUsage.objects.select_for_update().get_or_create(
                guest_hash=guest_hash, window_start=day, defaults={"expires_at": reset_at}
            )
            if usage.successful_turns + usage.pending_slots >= policy.guest_turns:
                raise _quota_error(
                    "GUEST_AI_LIMIT_REACHED", "Guest AI allowance exhausted.", reset_at, guest=True
                )
            actor = {"guest": usage}
        else:
            usage, _ = AccountUsage.objects.select_for_update().get_or_create(
                user_id=user_id, window_start=day
            )
            if usage.successful_turns + usage.pending_slots >= policy.account_turns:
                raise _quota_error("AI_LIMIT_REACHED", "Daily AI allowance exhausted.", reset_at)
            actor = {"account": usage}
        budget, _ = ModelBudget.objects.select_for_update().get_or_create(window_start=day)
        if (
            budget.charged_micros + budget.reserved_micros + cost_ceiling_micros
            > policy.daily_budget_micros
        ):
            raise ApiProblem(
                503, "AI_BUDGET_UNAVAILABLE", "AI search is unavailable.", retryable=True
            )
        usage.pending_slots += 1
        usage.save(update_fields=["pending_slots"])
        budget.reserved_micros += cost_ceiling_micros
        budget.save(update_fields=["reserved_micros"])
        return SearchReservation.objects.create(
            **actor,
            budget=budget,
            cost_ceiling_micros=cost_ceiling_micros,
            deadline_at=current + timedelta(seconds=deadline_seconds),
        ).pk


@transaction.atomic
def settle(reservation_id: UUID, *, succeeded: bool, actual_cost_micros: int | None) -> bool:
    if type(succeeded) is not bool:
        raise ValueError("A definite successful or unsuccessful outcome is required.")
    if actual_cost_micros is not None and (
        type(actual_cost_micros) is not int or not 0 <= actual_cost_micros <= MAX_LEDGER_VALUE
    ):
        raise ValueError("Provider cost must be a nonnegative integer.")
    reservation = SearchReservation.objects.select_for_update().get(pk=reservation_id)
    if reservation.settled_at is not None:
        return False
    usage = (
        GuestUsage.objects.select_for_update().get(pk=reservation.guest_id)
        if reservation.guest_id is not None
        else AccountUsage.objects.select_for_update().get(pk=reservation.account_id)
    )
    budget = ModelBudget.objects.select_for_update().get(pk=reservation.budget_id)
    usage.pending_slots -= 1
    usage.successful_turns += int(succeeded)
    usage.save(update_fields=["pending_slots", "successful_turns"])
    budget.reserved_micros -= reservation.cost_ceiling_micros
    budget.charged_micros += (
        reservation.cost_ceiling_micros if actual_cost_micros is None else actual_cost_micros
    )
    budget.save(update_fields=["reserved_micros", "charged_micros"])
    reservation.settled_at = timezone.now()
    reservation.save(update_fields=["settled_at"])
    return True


def reconcile_abandoned(*, limit=50):
    from django.db.models import Q

    expired = SearchReservation.objects.filter(settled_at=None).filter(
        Q(deadline_at__lte=timezone.now()) | Q(deadline_at=None)
    )
    ids = list(expired.order_by("deadline_at").values_list("pk", flat=True)[:limit])
    return sum(settle(pk, succeeded=False, actual_cost_micros=None) for pk in ids)


def charge_session_request(client_scope, key, policy):
    now = timezone.now().replace(minute=0, second=0, microsecond=0)
    _charge_network_attempt(
        "", key, now, max(10, policy.network_attempts * 2), "session:" + client_scope
    )
