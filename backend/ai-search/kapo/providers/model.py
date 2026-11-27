"""Extract listing attributes explicitly stated in seller text."""

import re
from collections.abc import Sequence
from datetime import UTC, datetime

from kapo_support.adapters import Outcome, Payload, ProviderResult, Result
from kapo_support.listing_content import matches_category_attribute


class ExplicitAttributeExtractor:
    """Build typed proposals with a verbatim seller-text citation."""

    def analyze_listing(
        self, images: Sequence[str], seller_text: str, category_schema: Payload
    ) -> Result:
        proposals = []
        for name, rule in category_schema.items():
            if not isinstance(rule, dict):
                continue
            kind = rule.get("type")
            pattern = rf"(?im)^\s*{re.escape(name)}\s*[:=]\s*([^\r\n;]+)"
            matches = list(re.finditer(pattern, seller_text))
            if len(matches) != 1:
                continue
            match = matches[0]
            text = match.group(1).strip()
            value: object = text
            if kind == "integer" and re.fullmatch(r"[+-]?\d{1,19}", text):
                value = int(text)
            elif kind == "number" and re.fullmatch(r"[+-]?\d{1,19}(?:[.,]\d{1,6})?", text):
                value = float(text.replace(",", "."))
            elif kind == "boolean":
                words = {
                    "true": True,
                    "yes": True,
                    "áno": True,
                    "false": False,
                    "no": False,
                    "nie": False,
                }
                value = words.get(text.casefold())
            if not isinstance(kind, str) or not matches_category_attribute(value, kind):
                continue
            proposals.append(
                {
                    "attribute": name,
                    "value": value,
                    "confidence": "high",
                    "evidence": {"quote": match.group(0).strip(), "literal": text},
                }
            )
        return ProviderResult(
            Outcome.SUCCEEDED,
            datetime.now(UTC),
            value={"proposed_attributes": proposals},
        )


FakeListingModel = ExplicitAttributeExtractor
