"""Cross-boundary verification against the foundation implementations."""

import importlib
from pathlib import Path
from uuid import uuid4

import pytest


def test_only_gateway_verified_context_can_create_an_owner_audit(owner_databases, monkeypatch):
    from kapo_support.auth import (
        SESSION_COOKIE,
        SessionResolution,
        SessionState,
        verify_context,
    )
    from kapo_support.records import AuditRecord

    source = Path(__file__).resolve().parents[2] / "backend/gateway"
    monkeypatch.syspath_prepend(str(source))
    gateway = importlib.import_module("kapo.middleware")
    key = "isolated-marketplace-signing-test-key"
    actor = uuid4()
    correlation = uuid4()

    async def resolver(_token):
        return SessionResolution(SessionState.AUTHENTICATED, actor)

    async def service(scope, receive, send):
        context = verify_context(
            dict(scope["headers"])[b"x-kapo-context"].decode(),
            issuer="gateway",
            audience="marketplace",
            key=key,
        )
        AuditRecord.record(
            actor=context.actor,
            target=None,
            action="listing.read",
            outcome="allowed",
            correlation_id=correlation,
        )
        await send({"status": 200})

    app = gateway.GatewayAuth(
        service,
        policies={"/api/v1/private": gateway.RoutePolicy("marketplace", authenticated=True)},
        resolve_session=resolver,
        origin="https://kapo.invalid",
        signing_keys={"marketplace": key},
        csrf_key="isolated-gateway-test-csrf-key-only",
    )

    def request(headers):
        sent = []

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "path": "/api/v1/private", "method": "GET", "headers": headers}
        with pytest.raises(StopIteration):
            app(scope, None, send).send(None)
        return sent[0]["status"]

    assert request([(b"x-kapo-context", b"browser-claim")]) == 401
    assert not AuditRecord.objects.filter(correlation_id=correlation).exists()
    assert request([(b"cookie", f"{SESSION_COOKIE}=fixture".encode())]) == 200
    assert AuditRecord.objects.get(correlation_id=correlation).actor == actor
    assert not AuditRecord.objects.using("other_owner").filter(correlation_id=correlation).exists()
