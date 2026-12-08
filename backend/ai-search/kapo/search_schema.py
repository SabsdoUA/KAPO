"""Provider-neutral fields for validated conversational patch proposals."""

TEXT_FILTERS = {"color": 120, "brand": 120, "geography": 160}
CRITERIA_FIELDS = {
    "category",
    "price_min_cents",
    "price_max_cents",
    "condition_set",
    "shipping",
    "pickup",
    "validated_attributes",
    "sort",
    "published_within_days",
    *TEXT_FILTERS,
}
