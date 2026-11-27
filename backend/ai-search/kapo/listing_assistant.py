"""Suggest listing attributes and prices without changing Marketplace state."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from statistics import median_low
from typing import Literal
from uuid import UUID

from kapo_support.adapters import Outcome, Payload, Result
from kapo_support.http import ApiProblem
from kapo_support.listing_content import matches_category_attribute

MAX_CENTS = 2**63 - 1


@dataclass(frozen=True, slots=True)
class SellerDraft:
    id: UUID
    owner_id: UUID
    version: int
    category_id: UUID | None
    category_rules: Mapping[str, Payload]
    attributes: Mapping[str, object]
    photo_refs: Mapping[UUID, str]
    seller_price: int | None = None
    listing_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Comparable:
    listing_id: UUID
    kind: Literal["asking", "verified_sold"]
    amount_cents: int


@dataclass(frozen=True, slots=True)
class SellerProposal:
    draft_version: int
    attributes: list[dict]
    questions: list[str]
    pricing: dict | None
    analysis_available: bool


PRICE_TEXT = {
    "en": {
        "labels": ("Quick sale", "Optimal price", "Negotiable price"),
        "basis": {
            "verified_sold": "Based on the median verified sale price.",
            "asking": "Based on the median asking price. Evidence of completed sales is limited.",
            "seller": "Based on your entered price. Comparable evidence is unavailable.",
        },
        "question": "Can you provide this attribute: {attribute}?",
    },
    "sk": {
        "labels": ("Rýchly predaj", "Optimálna cena", "Cena na dohodu"),
        "basis": {
            "verified_sold": "Vychádza z mediánu overených predajných cien.",
            "asking": "Vychádza z mediánu ponukových cien. Údaje o predajoch sú obmedzené.",
            "seller": "Vychádza zo zadanej ceny. Porovnateľné údaje nie sú dostupné.",
        },
        "question": "Vieš doplniť tento údaj: {attribute}?",
    },
}


def price_options(
    comparables: Sequence[Comparable], seller_price: int | None, locale: str
) -> dict | None:
    evidence = {
        (row.kind, row.listing_id): row
        for row in comparables
        if row.kind in {"asking", "verified_sold"}
        and isinstance(row.listing_id, UUID)
        and type(row.amount_cents) is int
        and 0 <= row.amount_cents <= MAX_CENTS
    }
    sales = [row.amount_cents for row in evidence.values() if row.kind == "verified_sold"]
    asking = [row.amount_cents for row in evidence.values() if row.kind == "asking"]
    if sales:
        bases, basis = sales, "verified_sold"
    elif asking:
        bases, basis = asking, "asking"
    elif type(seller_price) is int and 0 <= seller_price <= MAX_CENTS:
        bases, basis = [seller_price], "seller"
    else:
        return None
    center = median_low(bases)
    copy = PRICE_TEXT[locale]
    return {
        "strategies": [
            {
                "label": label,
                "price": {
                    "currency": "EUR",
                    "amount_cents": min(MAX_CENTS, center * percent // 100),
                },
                "rationale": copy["basis"][basis],
            }
            for label, percent in zip(copy["labels"], (90, 100, 110), strict=True)
        ],
        "confidence": "normal" if len(sales) >= 3 else "low",
        "evidence": [
            {
                "kind": row.kind,
                "listing_id": str(row.listing_id),
                "amount": {"currency": "EUR", "amount_cents": row.amount_cents},
            }
            for row in evidence.values()
        ],
    }


def _evidence(source: object, value: object, photo_ids: Sequence[str], message: str) -> dict | None:
    if not isinstance(source, dict):
        return None
    photo_id = source.get("photo_id")
    if isinstance(photo_id, str) and photo_id in photo_ids:
        return {"photo_id": photo_id}
    index = source.get("photo_index")
    if type(index) is int and 0 <= index < len(photo_ids):
        return {"photo_id": photo_ids[index]}
    quote = source.get("quote")
    if isinstance(quote, str) and 0 < len(quote.strip()) <= 240 and quote in message:
        literal = source.get("literal", str(value))
        if isinstance(literal, str) and literal and literal.casefold() in quote.casefold():
            if type(value) is bool:
                words = {"true", "yes", "áno"} if value else {"false", "no", "nie"}
                matched = literal.casefold() in words
            elif type(value) in {int, float}:
                try:
                    matched = Decimal(literal.replace(",", ".")) == Decimal(str(value))
                except InvalidOperation:
                    matched = False
            else:
                matched = literal.casefold() == str(value).casefold()
            if matched:
                return {"quote": quote}
    return None


def _attribute_proposals(
    entries: object, draft: SellerDraft, photo_ids: Sequence[str], message: str
) -> list[dict]:
    if not isinstance(entries, list):
        return []
    proposals = {}
    for entry in entries[:30]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("attribute")
        confidence = entry.get("confidence")
        if (
            not isinstance(name, str)
            or name not in draft.category_rules
            or name in draft.attributes
            or name in proposals
            or confidence not in ("medium", "high")
        ):
            continue
        value = entry.get("value")
        rule = draft.category_rules[name]
        kind = rule.get("type")
        if (
            not isinstance(kind, str)
            or not matches_category_attribute(value, kind)
            or ("allowed" in rule and value not in rule["allowed"])
        ):
            continue
        source = _evidence(entry.get("evidence"), value, photo_ids, message)
        if source is not None:
            proposals[name] = {
                "attribute": name,
                "value": value,
                "confidence": confidence,
                "evidence": source,
            }
    return list(proposals.values())


def assist_listing(
    *,
    actor: UUID,
    draft_id: UUID,
    draft_version: int,
    message: str,
    photo_ids: Sequence[UUID],
    locale: str,
    load_draft: Callable[[UUID, UUID], SellerDraft | None],
    comparables_for: Callable[[SellerDraft], Sequence[Comparable]],
    analyze: Callable[[Sequence[str], str, Payload], Result],
) -> SellerProposal:
    if not isinstance(message, str) or not message.strip() or len(message) > 5000:
        raise ApiProblem(422, "INVALID_DRAFT_MESSAGE", "Write a listing description or question.")
    if locale not in PRICE_TEXT or len(photo_ids) > 10 or len(set(photo_ids)) != len(photo_ids):
        raise ApiProblem(
            422, "INVALID_DRAFT_CONTEXT", "Choose a language and distinct draft photos."
        )
    draft = load_draft(actor, draft_id)
    if draft is None or draft.owner_id != actor or draft.id != draft_id:
        raise ApiProblem(404, "DRAFT_NOT_FOUND", "This draft is unavailable.")
    if draft.version != draft_version:
        raise ApiProblem(
            412, "STALE_VERSION", "This draft has changed.", current_version=draft.version
        )
    if any(photo not in draft.photo_refs for photo in photo_ids):
        raise ApiProblem(422, "PHOTO_NOT_AVAILABLE", "Use validated photos from this draft.")
    required = [
        name
        for name, rule in draft.category_rules.items()
        if rule.get("required") is True and name not in draft.attributes
    ]
    attrs = []
    available = False
    if draft.category_rules:
        provider_schema = {name: dict(rule) for name, rule in draft.category_rules.items()}
        try:
            result = analyze(
                [draft.photo_refs[photo] for photo in photo_ids], message, provider_schema
            )
        except OSError:
            result = None
        if result is not None and result.outcome == Outcome.SUCCEEDED and result.value is not None:
            entries = result.value.get("proposed_attributes")
            available = isinstance(entries, list)
            attrs = _attribute_proposals(
                entries, draft, [str(photo) for photo in photo_ids], message
            )
    try:
        comparables = comparables_for(draft) if draft.category_id is not None else ()
    except OSError:
        comparables = ()
    return SellerProposal(
        draft.version,
        attrs,
        [PRICE_TEXT[locale]["question"].format(attribute=name) for name in required],
        price_options(comparables, draft.seller_price, locale),
        available,
    )
