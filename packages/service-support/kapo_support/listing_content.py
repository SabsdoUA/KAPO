"""Canonical digest for the immutable listing snapshot sent to moderation."""

import json
from hashlib import sha256
from math import isfinite

from .adapters import Payload


def listing_content_hash(content: Payload) -> str:
    canonical = json.dumps(
        dict(content), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def matches_category_attribute(value: object, kind: str) -> bool:
    if kind == "string":
        return isinstance(value, str) and 0 < len(value.strip()) <= 180
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        return type(value) is int and -(2**63) <= value < 2**63
    if kind == "number":
        return (type(value) is int and -(2**63) <= value < 2**63) or (
            type(value) is float and isfinite(value)
        )
    return False
