"""Authentication primitives for the gateway and its receiving services."""

from dataclasses import dataclass
from enum import StrEnum
from hmac import compare_digest
from http.cookies import SimpleCookie
from time import time
from uuid import UUID

from django.core.signing import BadSignature, Signer
from django.utils.crypto import salted_hmac

SESSION_COOKIE = "__Host-kapo_session"
CSRF_COOKIE = "__Host-kapo_csrf"
CONTEXT_HEADER = b"x-kapo-context"
CONTEXT_TTL_SECONDS = 30


class SessionState(StrEnum):
    AUTHENTICATED = "authenticated"
    ABSENT = "absent"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class SessionResolution:
    state: SessionState
    actor: UUID | None = None

    def __post_init__(self) -> None:
        if self.state == SessionState.AUTHENTICATED:
            if not isinstance(self.actor, UUID):
                raise ValueError("Authenticated session requires an actor UUID")
        elif self.actor is not None:
            raise ValueError("Only authenticated sessions carry an actor")


@dataclass(frozen=True, slots=True)
class ServiceContext:
    issuer: str
    audience: str
    actor: UUID | None
    client_scope: str | None = None


class InvalidContext(ValueError):
    """The request has no trustworthy service context."""


def _signer(key: str) -> Signer:
    if len(key) < 32:
        raise ValueError("A dedicated service signing key is required")
    return Signer(key=key, salt="kapo.service-context.v1", fallback_keys=[])


def sign_context(
    *,
    key: str,
    issuer: str,
    audience: str,
    actor: UUID | None = None,
    now: int | None = None,
    client_scope: str | None = None,
) -> str:
    """Sign service identity and optional user identity without role claims."""
    return _signer(key).sign_object(
        {
            "iss": issuer,
            "aud": audience,
            "actor": str(actor) if actor is not None else None,
            "iat": int(time()) if now is None else now,
            "client_scope": client_scope,
        }
    )


def verify_context(
    token: str, *, key: str, issuer: str, audience: str, now: int | None = None
) -> ServiceContext:
    """Verify a caller/audience-specific signature, then enforce its short lifetime."""
    if not token or len(token) > 1024:
        raise InvalidContext("Invalid signed service context")
    signer = _signer(key)
    try:
        claims = signer.unsign_object(token)
        issued = claims["iat"]
        if (
            claims["iss"] != issuer
            or claims["aud"] != audience
            or type(issued) is not int
            or not 0 <= (int(time()) if now is None else now) - issued < CONTEXT_TTL_SECONDS
        ):
            raise ValueError
        actor = None if claims["actor"] is None else UUID(claims["actor"])
        scope = claims.get("client_scope")
        if scope is not None and (
            not isinstance(scope, str)
            or len(scope) != 64
            or any(character not in "0123456789abcdef" for character in scope)
        ):
            raise ValueError
    except (BadSignature, ValueError, TypeError, KeyError, AttributeError) as error:
        raise InvalidContext("Invalid signed service context") from error
    return ServiceContext(issuer, audience, actor, scope)


def csrf_token(session: str, *, key: str) -> str:
    if len(key) < 32 or not session:
        raise ValueError("CSRF requires a gateway key and a session")
    return salted_hmac("kapo.csrf.v1", session, secret=key, algorithm="sha256").hexdigest()


def valid_csrf(cookie: str, header: str, session: str, *, key: str) -> bool:
    if len(cookie) != 64 or len(header) != 64 or not cookie.isascii() or not header.isascii():
        return False
    return compare_digest(cookie, header) and compare_digest(header, csrf_token(session, key=key))


def browser_cookie(name: str, value: str, *, max_age: int) -> str:
    """Format a host-only Secure cookie for the future Identity integration."""
    if name not in {SESSION_COOKIE, CSRF_COOKIE} or max_age < 0:
        raise ValueError("Invalid authentication cookie")
    jar = SimpleCookie()
    jar[name] = value
    jar[name]["path"] = "/"
    jar[name]["max-age"] = max_age
    jar[name]["secure"] = True
    jar[name]["samesite"] = "Lax"
    if name == SESSION_COOKIE:
        jar[name]["httponly"] = True
    return jar[name].OutputString()
