"""Extract listing attributes the seller stated, with a verbatim citation."""

import re
from collections.abc import Sequence
from datetime import UTC, datetime

from kapo_support.adapters import Outcome, Payload, ProviderResult, Result
from kapo_support.listing_content import matches_category_attribute

UNIT_SUFFIX = re.compile(r"_(cm|mm|gb|tb|mp|kg|km|mah|w|kw|l|inch)$")
SENTENCE = re.compile(r"[^.!?\n]{1,240}")


def _sentence_with(text, start, end):
    """The seller's own sentence around a match, used verbatim as evidence."""
    for match in SENTENCE.finditer(text):
        if match.start() <= start and end <= match.end():
            return match.group(0).strip()
    return None


def _from_prose(name, rule, text):
    """Propose one value the seller wrote in free text; skip anything ambiguous.

    Only values that appear verbatim are proposed: an allowed option named in the text,
    or a quantity written with the attribute's unit (width_cm ← "120 cm"). The seller
    reviews every proposal, and none is applied without their confirmation.
    """
    kind = rule.get("type")
    found = {}
    if isinstance(rule.get("allowed"), list):
        for value in rule["allowed"]:
            if isinstance(value, str) and value:
                pattern = r"(?<!\w)" + re.escape(value) + r"(?!\w)"
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    found.setdefault(value, match)
    elif kind in ("integer", "number") and (unit := UNIT_SUFFIX.search(name)):
        pattern = r"(?<![\w.,])(\d{1,6}(?:[.,]\d{1,3})?)\s?" + unit.group(1) + r"\b"
        for match in re.finditer(pattern, text, re.IGNORECASE):
            literal = match.group(1)
            if kind == "integer":
                if not literal.isdigit():
                    continue
                found.setdefault(int(literal), match)
            else:
                found.setdefault(float(literal.replace(",", ".")), match)
    if len(found) != 1:
        return None
    ((value, match),) = found.items()
    quote = _sentence_with(text, match.start(), match.end())
    literal = match.group(1) if kind in ("integer", "number") else match.group(0)
    if quote is None or not matches_category_attribute(value, kind):
        return None
    return {
        "attribute": name,
        "value": value,
        "confidence": "medium",
        "evidence": {"quote": quote, "literal": literal},
    }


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
        stated = {proposal["attribute"] for proposal in proposals}
        proposals.extend(
            proposal
            for name, rule in category_schema.items()
            if name not in stated and isinstance(rule, dict)
            if (proposal := _from_prose(name, rule, seller_text)) is not None
        )
        return ProviderResult(
            Outcome.SUCCEEDED,
            datetime.now(UTC),
            value={"proposed_attributes": proposals},
        )


FakeListingModel = ExplicitAttributeExtractor
