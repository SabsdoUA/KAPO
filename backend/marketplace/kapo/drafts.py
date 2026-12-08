"""Owner-scoped recoverable drafts and confirmation of their current values."""

from collections.abc import Mapping
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from kapo_support.http import ApiProblem, require_version
from kapo_support.listing_content import matches_category_attribute

from .models import (
    Category,
    Condition,
    Draft,
    DraftUpload,
    DraftUploadState,
    Listing,
    ListingRevision,
    validate_modes,
)

TEXT_LIMITS = {"title": 180, "description": 5000, "location": 100}
BASE_FIELDS = (*TEXT_LIMITS, "category_id", "condition", "price", "fulfillment_options")
DRAFT_FIELDS = {*BASE_FIELDS, "attributes"}
# "Darujem zadarmo" / "Free to give away": every listing in it is priced at 0 EUR.
FREE_CATEGORY_ID = "36933578-c902-5316-a56b-5c0b1afac673"
FREE_PRICE = {"currency": "EUR", "amount_cents": 0}
FREE_PRICE_MESSAGE = "Listings in this category are always free. The price must be 0 EUR."


def _invalid(field: str, message: str) -> ApiProblem:
    return ApiProblem(422, "INVALID_DRAFT_FIELD", message, field_errors={field: [message]})


def _category(value: str | UUID) -> Category:
    try:
        category_id = value if isinstance(value, UUID) else UUID(value)
    except (AttributeError, TypeError, ValueError):
        raise _invalid("category_id", "Choose an available category.") from None
    category = Category.objects.filter(pk=category_id).first()
    if category is None:
        raise _invalid("category_id", "Choose an available category.")
    return category


def _owned(owner: UUID):
    return Draft.objects.filter(owner_id=owner, listing__seller_id=owner)


def list_drafts(owner: UUID):
    return (
        _owned(owner)
        .select_related("listing__category")
        .prefetch_related(
            Prefetch(
                "uploads",
                queryset=DraftUpload.objects.exclude(state=DraftUploadState.CLEANUP).order_by(
                    "position"
                ),
                to_attr="visible_uploads",
            ),
            Prefetch(
                "listing__revisions",
                queryset=ListingRevision.objects.order_by("-revision_number")[:1],
                to_attr="latest_revisions",
            ),
        )
        .order_by("-updated_at", "pk")
    )


def get_draft(owner: UUID, draft_id: UUID, *, lock: bool = False) -> Draft:
    candidates = _owned(owner)
    if lock:
        candidates = candidates.select_for_update(of=("self",))
    draft = candidates.filter(pk=draft_id).first()
    if draft is None:
        raise ApiProblem(404, "DRAFT_NOT_FOUND", "This draft is unavailable.")
    return draft


def create_draft(
    owner: UUID, *, category_id: UUID | None = None, description: str | None = None
) -> Draft:
    fields = {}
    category = _category(category_id) if category_id is not None else None
    if category is not None:
        fields["category_id"] = str(category.pk)
        if fields["category_id"] == FREE_CATEGORY_ID:
            fields["price"] = dict(FREE_PRICE)
    if description is not None:
        fields["description"] = _text("description", description)
    with transaction.atomic():
        listing = Listing.objects.create(seller_id=owner, category=category)
        return Draft.objects.create(listing=listing, owner_id=owner, proposed_content=fields)


def _text(field: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > TEXT_LIMITS[field]:
        raise _invalid(field, f"Enter between 1 and {TEXT_LIMITS[field]} characters.")
    return value.strip()


def _price(value: object) -> dict:
    if (
        not isinstance(value, dict)
        or set(value) != {"currency", "amount_cents"}
        or value["currency"] != "EUR"
        or type(value["amount_cents"]) is not int
        or not 0 <= value["amount_cents"] <= 2**63 - 1
    ):
        raise _invalid("price", "Enter a price in EUR cents.")
    return value


def _attributes(value: object, category: Category | None) -> dict:
    if not isinstance(value, dict) or len(value) > 30:
        raise _invalid("attributes", "Provide valid category attributes.")
    rules = category.attribute_rules if category is not None else {}
    for name, item in value.items():
        if name not in rules or not matches_category_attribute(item, rules[name]["type"]):
            raise _invalid("attributes", "An attribute is unsupported or has an invalid value.")
    return value


def _updated_content(current: dict, changes: Mapping) -> dict:
    if set(changes) - DRAFT_FIELDS:
        raise _invalid("fields", "Choose editable draft fields.")
    existing_category = current.get("category_id")
    category_id = changes.get("category_id", existing_category)
    category = (
        _category(category_id) if category_id is not None or "category_id" in changes else None
    )
    updated = dict(current)
    if category is not None:
        updated["category_id"] = str(category.pk)
    if category is not None and str(category.pk) != existing_category:
        rules = category.attribute_rules
        if "attributes" in updated:
            updated["attributes"] = {
                name: value
                for name, value in updated["attributes"].items()
                if name in rules and matches_category_attribute(value, rules[name]["type"])
            }
        modes = updated.get("fulfillment_options", [])
        if modes and set(modes) - set(category.allowed_fulfillment_modes):
            updated.pop("fulfillment_options")
    for field in TEXT_LIMITS.keys() & changes.keys():
        updated[field] = _text(field, changes[field])
    if "price" in changes:
        updated["price"] = _price(changes["price"])
    if updated.get("category_id") == FREE_CATEGORY_ID:
        # An explicit nonzero price is refused. A price left over from another
        # category, or saved before this rule existed, follows the category to 0.
        if "price" in changes and updated["price"] != FREE_PRICE:
            raise _invalid("price", FREE_PRICE_MESSAGE)
        updated["price"] = dict(FREE_PRICE)
    elif existing_category == FREE_CATEGORY_ID and "price" not in changes:
        # The 0 EUR came from the free category, not from the seller.
        updated.pop("price", None)
    if "condition" in changes:
        if changes["condition"] not in Condition.values:
            raise _invalid("condition", "Choose new or used.")
        updated["condition"] = changes["condition"]
    if "attributes" in changes:
        updated["attributes"] = _attributes(changes["attributes"], category)
    if "fulfillment_options" in changes:
        modes = changes["fulfillment_options"]
        if modes != []:
            try:
                validate_modes(modes)
            except DjangoValidationError:
                raise _invalid(
                    "fulfillment_options", "Choose supported fulfillment methods."
                ) from None
        if category is not None and set(modes) - set(category.allowed_fulfillment_modes):
            raise _invalid("fulfillment_options", "These methods are unavailable in this category.")
        updated["fulfillment_options"] = modes
    return updated


def _confirmation_values(content: dict) -> dict:
    values = {key: value for key, value in content.items() if key != "attributes"}
    attributes = content.get("attributes", {})
    values.update({f"attributes.{key}": value for key, value in attributes.items()})
    if attributes:
        values["attributes"] = attributes
    return values


def save_draft(
    owner: UUID,
    draft_id: UUID,
    if_match: str | None,
    *,
    fields: Mapping | None = None,
    confirmed_fields: list[str] | None = None,
) -> Draft:
    if fields is not None and not isinstance(fields, Mapping):
        raise _invalid("fields", "Provide a mapping of changed draft fields.")
    with transaction.atomic():
        draft = get_draft(owner, draft_id, lock=True)
        require_version(if_match, draft.draft_version)
        updated = _updated_content(draft.proposed_content, fields or {})
        values = _confirmation_values(updated)
        if confirmed_fields is None:
            old_values = _confirmation_values(draft.proposed_content)
            same_category = draft.proposed_content.get("category_id") == updated.get("category_id")
            confirmed = [
                field
                for field in draft.confirmed_fields
                if field in values
                and values[field] == old_values.get(field)
                and (same_category or not field.startswith("attributes"))
            ]
        else:
            if (
                not isinstance(confirmed_fields, list)
                or any(
                    not isinstance(field, str) or field not in values for field in confirmed_fields
                )
                or len(set(confirmed_fields)) != len(confirmed_fields)
            ):
                raise _invalid("confirmed_fields", "Confirm only values present in the draft.")
            confirmed = confirmed_fields
        if updated != draft.proposed_content or confirmed != draft.confirmed_fields:
            draft.proposed_content = updated
            draft.confirmed_fields = confirmed
            draft.draft_version += 1
            draft.updated_at = timezone.now()
            draft.save(
                update_fields=[
                    "proposed_content",
                    "confirmed_fields",
                    "draft_version",
                    "updated_at",
                ]
            )
        return draft


def publication_errors(draft: Draft, *, category: Category | None = None) -> dict[str, list[str]]:
    values = draft.proposed_content
    errors = {field: ["This field is required."] for field in BASE_FIELDS if field not in values}
    if not values.get("fulfillment_options"):
        errors["fulfillment_options"] = ["Choose at least one fulfillment method."]
    if "category_id" not in errors:
        if category is None or str(category.pk) != values["category_id"]:
            category = _category(values["category_id"])
        attrs = values.get("attributes", {})
        _attributes(attrs, category)
        for field, rule in category.attribute_rules.items():
            if rule["required"] and field not in attrs:
                errors[f"attributes.{field}"] = ["This category attribute is required."]
        if set(values.get("fulfillment_options", ())) - set(category.allowed_fulfillment_modes):
            errors["fulfillment_options"] = ["Choose currently available fulfillment methods."]
        if "attributes" not in draft.confirmed_fields:
            for name in attrs:
                field = f"attributes.{name}"
                if field not in draft.confirmed_fields:
                    errors[field] = ["Confirm the current value."]
    if values.get("category_id") == FREE_CATEGORY_ID and values.get("price") != FREE_PRICE:
        errors["price"] = [FREE_PRICE_MESSAGE]
    elif "price" in values and "price" not in draft.confirmed_fields:
        errors["price"] = ["Confirm the current price."]
    return errors
