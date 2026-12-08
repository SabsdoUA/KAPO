"""Owner and reviewer access to exact-revision moderation."""

from functools import wraps
from uuid import UUID

from django.conf import settings
from django.db import OperationalError
from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit
from kapo_support.private_api import (
    caller,
    idempotency_key,
    json_body,
    require_identity_grant,
    signed_json,
)

from ..decisions import decide_as_staff
from ..models.cases import Decision, ModerationCase, Status


def _api(method):
    def bind(view):
        @wraps(view)
        def endpoint(request, *args, **kwargs):
            try:
                if request.method != method:
                    raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Unsupported request method.")
                ctx = caller(
                    request,
                    key=getattr(settings, "MODERATION_GATEWAY_KEY", ""),
                    issuer="gateway",
                    audience="moderation",
                )
                if ctx.actor is None:
                    raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
                response = view(request, ctx.actor, *args, **kwargs)
            except ApiProblem as error:
                response = error.response()
            except OperationalError:
                response = ApiProblem(
                    503, "MODERATION_UNAVAILABLE", "Try again later.", retryable=True
                ).response()
            response["Cache-Control"] = "no-store"
            return response

        return csrf_exempt(endpoint)

    return bind


def _staff(actor, action, case_id=None):
    require_identity_grant(
        issuer="moderation",
        key=getattr(settings, "MODERATION_IDENTITY_KEY", ""),
        actor=actor,
        action=action,
        resource={"case_id": str(case_id)} if case_id else {},
    )


def _case(case_id):
    row = ModerationCase.objects.filter(Q(pk=case_id) | Q(revision_id=case_id)).first()
    if row is None:
        raise ApiProblem(404, "CASE_NOT_FOUND", "This moderation case is unavailable.")
    return row


def _data(row):
    data = {
        "id": row.pk,
        "revision_id": row.revision_id,
        "status": row.status,
        "version": row.version,
        "rule_version": row.rule_version,
        "listing_id": row.listing_id,
    }
    ordered = getattr(row, "ordered_decisions", None)
    latest = (
        row.decisions.order_by("-version").first() if ordered is None else next(iter(ordered), None)
    )
    if latest is not None:
        data["reason"] = latest.reason
        data.update(
            {
                key: latest.assessment[key]
                for key in ("violations", "suggested_changes")
                if key in latest.assessment
            }
        )
        if latest.outcome == Status.PROHIBITED:
            # Statement of reasons for the seller: which rule, on what basis, the facts
            # it relied on and whether the decision was automated.
            data["prohibition"] = {
                "rule": latest.assessment.get("rule"),
                "basis": latest.assessment.get("basis"),
                "matched": latest.assessment.get("matched", []),
                "automated": latest.automated,
                "decided_at": latest.decided_at.isoformat(),
            }
    return data


@_api("GET")
def case_resource(request, actor, case_id):
    row = _case(case_id)
    data = _data(row)
    if row.seller_id != actor or request.GET.get("view") == "review":
        try:
            _staff(actor, "ops.moderation.review", row.pk)
        except ApiProblem as error:
            if error.status != 403:
                raise
            raise ApiProblem(
                404, "CASE_NOT_FOUND", "This moderation case is unavailable."
            ) from None
        snapshot = signed_json(
            "marketplace",
            f"/internal/v1/listing-revisions/{row.revision_id}/review",
            issuer="moderation",
            audience="marketplace",
            key=getattr(settings, "MARKETPLACE_MODERATION_KEY", ""),
            unavailable_code="MARKETPLACE_UNAVAILABLE",
        )
        if snapshot.get("content_hash") != row.content_hash:
            raise ApiProblem(409, "REVISION_CONFLICT", "The submitted content has changed.")
        data["review"] = {"fields": snapshot["fields"], "photos": snapshot["photos"]}
    return JsonResponse(data)


@_api("GET")
def review_queue(request, actor):
    _staff(actor, "ops.moderation.review")
    state = request.GET.get("state")
    if state and state not in Status.values:
        raise ApiProblem(422, "INVALID_CASE_STATE", "Choose a valid queue state.")
    rows = ModerationCase.objects.prefetch_related(
        Prefetch(
            "decisions", queryset=Decision.objects.order_by("-version"), to_attr="ordered_decisions"
        )
    ).order_by("created_at", "pk")
    rows = (
        rows.filter(status=state)
        if state
        else rows.filter(status__in=[Status.PENDING, Status.REVIEW_REQUIRED])
    )
    cursor = CursorCodec(settings.SECRET_KEY, f"moderation:{actor}:{state}")
    offset = int(cursor.decode(request.GET.get("cursor")) or "0")
    limit = page_limit(request.GET.get("limit"))
    batch = list(rows[offset : offset + limit + 1])
    return JsonResponse(
        {
            "items": [_data(row) for row in batch[:limit]],
            "next_cursor": cursor.encode(str(offset + limit)) if len(batch) > limit else None,
        }
    )


@_api("POST")
def review_decision(request, actor, case_id):
    _staff(actor, "ops.moderation.decide", case_id)
    row = _case(case_id)
    body = json_body(request, required={"revision_id", "outcome", "reason", "rule_version"})
    try:
        revision = UUID(body["revision_id"])
        if type(body["rule_version"]) is not int or not isinstance(body["outcome"], str):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise ApiProblem(
            422, "INVALID_DECISION", "Supply the exact revision and rule version."
        ) from None
    decision = decide_as_staff(
        row.pk,
        staff_actor=actor,
        revision_id=revision,
        if_match=request.headers.get("If-Match"),
        idempotency_key=idempotency_key(request),
        rule_version=body["rule_version"],
        outcome=body["outcome"],
        reason=body["reason"],
    )
    return JsonResponse(
        {
            "id": decision.pk,
            "outcome": decision.outcome,
            "reason": decision.reason,
            "version": decision.version,
        },
        status=201,
    )
