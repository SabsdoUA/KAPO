"""Exercise a running Alpha through its public origin and the T011 response schemas."""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]


def check(origin):
    opener = build_opener(ProxyHandler({}))
    api = json.loads((ROOT / "packages/contracts/http/openapi.yaml").read_text(encoding="utf8"))

    def request(path, status=200, method="GET"):
        try:
            result = opener.open(Request(origin + path, method=method), timeout=5)
        except HTTPError as exc:
            result = exc
        with result:
            assert result.status == status, (path, result.status)
            return result.read()

    def document(path, schema):
        data = json.loads(request(path))
        Draft202012Validator(
            {"$ref": "#/components/schemas/" + schema, "components": api["components"]},
            format_checker=FormatChecker(),
        ).validate(data)
        return data

    assert json.loads(request("/health/ready"))["status"] == "ready"
    try:
        session = json.loads(request("/api/alpha/listings"))
        assert session.get("csrf_token")
    except (AssertionError, ValueError) as exc:
        raise SystemExit(
            f"Publishing is unavailable at {origin}. "
            "Restart the current Alpha launcher on that port."
        ) from exc
    cats = document("/api/v1/categories", "CategoryPage")["items"]
    items = document("/api/v1/listings", "ListingSummaryPage")["items"]
    assert cats and len(items) >= 12
    for row in items:
        detail = document("/api/v1/listings/" + row["id"], "ListingDetail")
        assert detail["id"] == row["id"] and detail["purchase_eligible"] is False
        assert request(row["image_url"])
        assert b'id="root"' in request("/listings/" + row["id"])
    page = document("/api/v1/listings?limit=1", "ListingSummaryPage")
    query = urlencode({"cursor": page["next_cursor"], "limit": 1})
    assert document("/api/v1/listings?" + query, "ListingSummaryPage")["items"] == items[1:2]
    for cat in cats:
        filtered = document("/api/v1/listings?category=" + cat["id"], "ListingSummaryPage")
        assert filtered["items"]
        for item in filtered["items"]:
            assert (
                json.loads(request("/api/v1/listings/" + item["id"]))["category"]["id"] == cat["id"]
            )
    for suffix in ["?cursor=bad", "?limit=0", "?category=bad", "?sort=bad"]:
        request("/api/v1/listings" + suffix, 400)
    request("/api/v1/listings/00000000-0000-4000-8000-000000000000", 404)
    request("/api/v1/listings", 405, "POST")
    for path in ["/", "/favorites", "/categories", "/sell"]:
        assert b'id="root"' in request(path)
    print(
        f"Alpha smoke passed: {len(cats)} categories, {len(items)} listings; "
        "schemas, media, paging, filters, errors and deep links."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default="http://127.0.0.1:8080")
    check(parser.parse_args().origin)
