"""Verify recoverable drafts and category-specific seller confirmation."""

from test_listing_lifecycle import run_probe


def test_category_requirements_and_confirmation_follow_the_current_draft_values():
    run_probe(
        """
from kapo.drafts import create_draft, get_draft, list_drafts, publication_errors, save_draft

category.attribute_rules = {"material": {"type": "string", "required": True}}
category.allowed_fulfillment_modes = ["pickup"]
category.full_clean()
category.save()
draft = create_draft(seller, category_id=category.pk, description="Used desk")
assert get_draft(seller, draft.pk).proposed_content["description"] == "Used desk"
assert [row.pk for row in list_drafts(seller)] == [draft.pk]
assert not list_drafts(uuid4()).exists()


def save(current, fields=None, confirmations=None):
    return save_draft(
        seller, current.pk, str(current.draft_version), fields=fields,
        confirmed_fields=confirmations,
    )


problem(422, lambda: save(draft, {"fulfillment_options": ["shipping"]}))
problem(422, lambda: save(draft, {"attributes": {"invented": "unknown"}}))
problem(422, lambda: save(draft, {"attributes": {"material": False}}))
problem(422, lambda: save(draft, confirmations=["missing"]))

fields = {
    "title": "Desk", "location": "Bratislava", "condition": "used",
    "price": {"currency": "EUR", "amount_cents": 24000}, "fulfillment_options": ["pickup"],
}
partial = save(draft, fields)
assert set(publication_errors(partial)) == {"attributes.material", "price"}
confirmed = save(partial, {"attributes": {"material": "oak"}}, ["attributes.material", "price"])
assert not publication_errors(confirmed)
unchanged = save(confirmed, {"attributes": {"material": "oak"}})
assert unchanged.draft_version == confirmed.draft_version
changed = save(confirmed, {"attributes": {"material": "pine"}})
assert changed.confirmed_fields == ["price"]
assert set(publication_errors(changed)) == {"attributes.material"}
price_changed = save(changed, {"price": {"currency": "EUR", "amount_cents": 23000}})
assert set(publication_errors(price_changed)) == {"attributes.material", "price"}
"""
    )
