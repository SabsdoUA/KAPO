"""Record only decisions attributable to the exact submitted revision."""

import re
from collections.abc import Callable
from uuid import UUID

from django.db import transaction
from kapo_support.adapters import Outcome as ProviderOutcome
from kapo_support.adapters import Payload, Result
from kapo_support.events import enqueue
from kapo_support.http import ApiProblem, idempotency_conflict, require_version
from kapo_support.listing_content import listing_content_hash
from kapo_support.observability import correlation_id
from kapo_support.records import IdempotencyConflict, IdempotencyRecord

from . import prohibited
from .models.cases import Decision, ModerationCase, Outcome, Status

POLICY_PROPOSALS = {
    "approve": (Outcome.APPROVED, "RULE_APPROVED"),
    "reject": (Outcome.REJECTED, "RULE_REJECTED"),
    "review": (Outcome.REVIEW_REQUIRED, "REVIEW_REQUIRED"),
}
HUMAN_REVIEW = "A moderator needs to review this listing."
FINAL = {Status.APPROVED, Status.REJECTED, Status.PROHIBITED, Status.UNAVAILABLE}
PROHIBITED_REASONS = {
    "controlled_drugs": (
        "Offering narcotic or psychotropic substances, including cannabis, is prohibited by "
        "Act No. 139/1998 Coll. (§ 4 and Annex 1) and Criminal Code No. 300/2005 Coll. "
        "(§ 135b(2), § 173(1))."
    ),
    "weapons": "KAPO platform rule: real working firearms and live ammunition cannot be sold.",
    "explosives": "KAPO platform rule: explosives and dangerous substances cannot be sold.",
    "stolen_or_counterfeit": "KAPO platform rule: stolen or counterfeit goods cannot be sold.",
    "forged_documents": (
        "KAPO platform rule: forged documents and fraudulent services cannot be offered."
    ),
}


def open_listing_case(
    listing_id: UUID,
    revision_id: UUID,
    content_hash: str,
    rule_version: int,
    *,
    seller_id: UUID | None = None,
) -> ModerationCase:
    """Repeated submissions are keyed by the immutable revision and facts."""
    if (
        not isinstance(content_hash, str)
        or not re.fullmatch(r"[a-f0-9]{64}", content_hash)
        or type(rule_version) is not int
        or not 1 <= rule_version <= 2**31 - 1
    ):
        raise ApiProblem(422, "INVALID_REVISION", "Provide a valid content hash and rule version.")
    case, _ = ModerationCase.objects.get_or_create(
        revision_id=revision_id,
        defaults={
            "id": revision_id,
            "listing_id": listing_id,
            "seller_id": seller_id,
            "content_hash": content_hash,
            "rule_version": rule_version,
        },
    )
    if seller_id is not None and case.seller_id is None:
        ModerationCase.objects.filter(
            pk=case.pk,
            listing_id=listing_id,
            content_hash=content_hash,
            seller_id__isnull=True,
        ).update(seller_id=seller_id)
        case.refresh_from_db(fields=["seller_id"])
    if (
        case.listing_id != listing_id
        or case.content_hash != content_hash
        or (seller_id is not None and case.seller_id != seller_id)
    ):
        raise ApiProblem(
            409, "REVISION_CONFLICT", "The revision is already bound to other content."
        )
    return case


def _case(case_id: UUID) -> ModerationCase:
    case = ModerationCase.objects.select_for_update().filter(pk=case_id).first()
    if case is None:
        raise ApiProblem(404, "CASE_NOT_FOUND", "This moderation case is unavailable.")
    return case


def _exact_revision(case: ModerationCase, revision_id: UUID, rule_version: int) -> None:
    if case.revision_id != revision_id or case.rule_version != rule_version:
        raise ApiProblem(409, "REVISION_CONFLICT", "The submitted revision or rule has changed.")


def _record(
    case: ModerationCase,
    outcome: Outcome,
    code: str,
    reason: str,
    staff: UUID | None = None,
    *,
    assessment=None,
) -> Decision:
    case.version += 1
    case.status = outcome.value
    case.save(update_fields=["version", "status"])
    decision = Decision.objects.create(
        case=case,
        version=case.version,
        rule_version=case.rule_version,
        outcome=outcome,
        reason_code=code,
        reason=reason,
        assessment=assessment or {},
        automated=staff is None,
        staff_actor=staff,
    )
    enqueue(
        {
            "event_id": str(decision.pk),
            "type": "moderation.decided",
            "schema_version": 1,
            "producer": "Moderation",
            "aggregate_type": "moderation-case",
            "aggregate_id": str(case.pk),
            "aggregate_version": case.version,
            "occurred_at": decision.decided_at.isoformat(),
            "correlation_id": str(correlation_id()),
            "causation_id": None,
            "data": {
                "case_id": str(case.pk),
                "decision_id": str(decision.pk),
                "revision_id": str(case.revision_id),
                "outcome": outcome.value,
                "reason_code": code,
                "rule_version": case.rule_version,
            },
        }
    )
    return decision


def decide_as_staff(
    case_id: UUID,
    *,
    revision_id: UUID,
    staff_actor: UUID,
    if_match: str | None,
    idempotency_key: str,
    rule_version: int,
    outcome: str,
    reason: str,
) -> Decision:
    """Record a decision for a reviewer authorized by the service boundary."""
    if (
        not isinstance(staff_actor, UUID)
        or outcome not in {Outcome.APPROVED, Outcome.REJECTED, Outcome.REVIEW_REQUIRED}
        or not isinstance(reason, str)
        or not reason.strip()
        or len(reason) > 500
    ):
        raise ApiProblem(422, "INVALID_DECISION", "Choose an outcome and provide a reason.")
    if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    with transaction.atomic():
        case = _case(case_id)
        if case.seller_id is not None and case.seller_id == staff_actor:
            # A staff grant never covers reviewing one's own listing.
            raise ApiProblem(403, "NOT_AUTHORIZED", "You cannot decide on your own listing.")
        _exact_revision(case, revision_id, rule_version)
        try:
            receipt, created = IdempotencyRecord.claim(
                actor=staff_actor,
                route=f"moderation.decide:{case_id}",
                key=idempotency_key,
                body={"outcome": outcome, "reason": reason, "rule_version": rule_version},
            )
        except IdempotencyConflict as error:
            raise idempotency_conflict() from error
        if not created:
            return Decision.objects.get(pk=receipt.result_ref)
        require_version(if_match, case.version)
        if case.status in FINAL:
            raise ApiProblem(409, "CASE_DECIDED", "This case already has a final decision.")
        decision = _record(case, Outcome(outcome), "STAFF_DECISION", reason.strip(), staff_actor)
        receipt.result_ref = decision.pk
        receipt.state = "succeeded"
        receipt.save(update_fields=["result_ref", "state"])
        return decision


def evaluate_listing(
    case_id: UUID,
    *,
    revision_id: UUID,
    content: Payload,
    moderate: Callable[[Payload, str], Result],
) -> Decision | None:
    """Evaluate trusted owner content. An unavailable provider preserves pending state."""
    snapshot = ModerationCase.objects.filter(pk=case_id).first()
    if snapshot is None:
        raise ApiProblem(404, "CASE_NOT_FOUND", "This moderation case is unavailable.")
    _exact_revision(snapshot, revision_id, snapshot.rule_version)
    if snapshot.content_hash != listing_content_hash(content):
        raise ApiProblem(409, "REVISION_CONFLICT", "The submitted content has changed.")
    if snapshot.status != Status.PENDING:
        return None
    fields = content.get("fields", content) if isinstance(content, dict) else {}
    confirmed = prohibited.check(fields if isinstance(fields, dict) else {})
    if confirmed is not None:
        # A confirmed prohibition never depends on the model being available.
        return _prohibit(
            case_id,
            snapshot,
            confirmed.rule,
            {"source": "rules", "matched": list(confirmed.matched)},
        )
    try:
        result = moderate(content, str(snapshot.rule_version))
    except OSError:
        return None
    if result.outcome == ProviderOutcome.FAILED:
        return None
    proposal, reason = "review", HUMAN_REVIEW
    if result.outcome == ProviderOutcome.SUCCEEDED and result.value is not None:
        proposed = result.value.get("proposal")
        reasons = result.value.get("reasons")
        if (
            isinstance(proposed, str)
            and proposed in POLICY_PROPOSALS
            and isinstance(reasons, list)
            and 1 <= len(reasons) <= 5
            and all(isinstance(item, str) and item.strip() for item in reasons)
        ):
            combined = " ".join(item.strip() for item in reasons)
            if len(combined) <= 500 and combined.isprintable():
                proposal, reason = proposed, combined
    value = result.value or {}
    metadata = {
        key: value[key] for key in ("model", "violations", "suggested_changes") if key in value
    }
    rule = prohibited.for_violations(value.get("violations")) if proposal == "reject" else None
    if rule is not None:
        # The model confirmed an offer that a prohibited-item rule covers.
        return _prohibit(case_id, snapshot, rule, {"source": "model", **metadata})
    with transaction.atomic():
        case = _case(case_id)
        _exact_revision(case, snapshot.revision_id, snapshot.rule_version)
        if case.version != snapshot.version or case.status != Status.PENDING:
            return None
        outcome, code = POLICY_PROPOSALS[proposal]
        return _record(case, outcome, code, reason, assessment=metadata)


def _prohibit(case_id, snapshot, rule, assessment) -> Decision | None:
    with transaction.atomic():
        case = _case(case_id)
        _exact_revision(case, snapshot.revision_id, snapshot.rule_version)
        if case.version != snapshot.version or case.status != Status.PENDING:
            return None
        return _record(
            case,
            Outcome.PROHIBITED,
            "PROHIBITED_ITEM",
            PROHIBITED_REASONS[rule.code],
            assessment={
                **assessment,
                "rule": rule.code,
                "basis": rule.basis,
                "ruleset_version": prohibited.RULESET_VERSION,
                "suggested_changes": [],
            },
        )


def fail_listing(case_id: UUID) -> None:
    with transaction.atomic():
        case = _case(case_id)
        if case.status == Status.PENDING:
            _record(
                case,
                Outcome.UNAVAILABLE,
                "MODERATION_UNAVAILABLE",
                "We could not check this listing. Your draft is saved. Submit it again to retry.",
            )
