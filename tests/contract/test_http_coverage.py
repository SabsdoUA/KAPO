import json
import re
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
HTTP = ROOT / "packages/contracts/http"
SPEC = ROOT / "spec-kit/specs/001-kapo-marketplace/contracts/http-api.md"
SURFACES = {
    "openapi.yaml": "/api/v1",
    "internal.openapi.yaml": "/internal/v1",
    "webhooks.openapi.yaml": "/integrations/v1",
}


def load(name):
    return json.loads((HTTP / name).read_text(encoding="utf8"))


def test_design_inventory():
    design = SPEC.read_text(encoding="utf8")
    rows = re.findall(r"^\| (GET|HEAD|POST|PUT|PATCH|DELETE) (/\S+) \|", design, re.M)
    expected = {
        (method, path if path.startswith("/internal/") else "/api/v1" + path)
        for method, path in rows
    }
    expected.update(("POST", p) for p in re.findall(r"`(/integrations/v1/[^`]+)`", design))
    actual = {
        (m.upper(), prefix + path)
        for name, prefix in SURFACES.items()
        for path, ops in load(name)["paths"].items()
        for m in ops
    }
    assert actual == expected
    models = design.split("## Shared representations")[1].split("## Identity")[0]
    assert set(re.findall(r"^\| (\w+) \|", models, re.M)) - {"Type"} <= (
        load("openapi.yaml")["components"]["schemas"].keys()
    )


def check_surface(name, count):
    doc = load(name)
    assert doc["servers"][0]["url"] == SURFACES[name]
    client = (ROOT / "frontend/src/app/api/generated.ts").read_text()
    client_ids = set(re.findall(r"^  (\w+): \{\n    method:", client, re.M))
    ids = {op["operationId"] for ops in doc["paths"].values() for op in ops.values()}
    assert len(ids) == count
    if name == "openapi.yaml":
        assert ids == client_ids
    else:
        assert ids.isdisjoint(client_ids)
    for schema in doc["components"]["schemas"].values():
        Draft202012Validator.check_schema(schema)
    for path, methods in doc["paths"].items():
        for op in methods.values():
            assert op["security"] or name == "openapi.yaml"
            params = [
                doc["components"]["parameters"][p["$ref"].split("/")[-1]] if "$ref" in p else p
                for p in op.get("parameters", [])
            ]
            assert {p["name"] for p in params if p["in"] == "path" and p["required"]} == (
                set(re.findall(r"\{(\w+)\}", path))
            )
            assert any(k.startswith("2") or k == "302" for k in op["responses"])

    def walk(value):
        if isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            if "$ref" in value:
                target = doc
                for part in value["$ref"].removeprefix("#/").split("/"):
                    target = target[part]
            for item in value.values():
                walk(item)

    walk(doc)


def test_surfaces():
    for name, count in zip(SURFACES, (97, 10, 2), strict=True):
        check_surface(name, count)


def test_command_examples():
    fixtures = json.loads((HTTP.parent / "fixtures/http-commands-v1.json").read_text())
    checked = set()
    checker = FormatChecker()

    @checker.checks("date-time", raises=ValueError)
    def timestamp(value):
        return not isinstance(value, str) or datetime.fromisoformat(value).utcoffset() is not None

    for name in ("openapi.yaml", "internal.openapi.yaml"):
        doc = load(name)
        for methods in doc["paths"].values():
            for op in methods.values():
                if "requestBody" not in op:
                    continue
                content = op["requestBody"]["content"]
                if "application/json" not in content:
                    assert all(
                        media["schema"] == {"type": "string", "format": "binary"}
                        for media in content.values()
                    )
                    continue
                key = op["operationId"]
                schema = content["application/json"]["schema"]
                validator = Draft202012Validator(
                    {**schema, "components": doc["components"]}, format_checker=checker
                )
                example = fixtures[key]
                validator.validate(example)
                assert not validator.is_valid(dict(example, undeclared_field=True)), key
                checked.add(key)
    assert checked == fixtures.keys()


def test_storage_and_price_boundaries():
    catalog = json.loads((HTTP.parent / "events/catalog.schema.json").read_text())
    defs = catalog["$defs"]
    complete = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/ValidateUpload"})
    uuid = "30000000-0000-4000-8000-000000000001"
    scope = dict(owner_id=uuid, listing_id=uuid, image_id=uuid, object_key="draft/photo")
    request = dict(operation_id=uuid, scope=scope, checksum="fixture-hash")
    result = dict(
        state="validated",
        scope=scope,
        bytes=123,
        width=10,
        height=10,
        detected_mime="image/png",
        checksum="fixture-hash",
        scan="clean",
        metadata_stripped=True,
        derivative_key="safe/photo",
    )
    complete.validate(dict(request=request, response=result))
    for field in ("scan", "metadata_stripped", "derivative_key"):
        assert not complete.is_valid(
            dict(
                request=request,
                response={key: value for key, value in result.items() if key != field},
            )
        )
    assert not complete.is_valid(dict(request=request, response=dict(result, original_url="raw")))
    price = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/AdvisePrice"})
    strategy = {"label": "standard", "amount_cents": 100, "rationale": "Seller estimate"}
    exchange = {
        "request": {"operation_id": uuid, "comparables": []},
        "response": {
            "observed_at": "2026-11-19T12:00:00Z",
            "status": "succeeded",
            "strategies": [strategy] * 3,
            "confidence": "low",
            "evidence": [],
        },
    }
    price.validate(exchange)
    exchange["response"]["confidence"] = "normal"
    assert not price.is_valid(exchange)
    exchange["response"]["confidence"] = "low"
    exchange["response"]["strategies"] = [{}, {}, {}]
    assert not price.is_valid(exchange)


def test_shared_http_guarantees():
    for filename in ("openapi.yaml", "internal.openapi.yaml"):
        doc = load(filename)
        for methods in doc["paths"].values():
            for op in methods.values():
                names = {p.get("$ref", "").split("/")[-1] for p in op.get("parameters", [])}
                if "IfMatch" in names:
                    assert {"412", "428"} <= op["responses"].keys()
                if "IdempotencyKey" in names:
                    assert {"200", "202", "409"} <= op["responses"].keys()
                if filename == "internal.openapi.yaml":
                    assert all("service" in auth for auth in op["security"])
    hooks = load("webhooks.openapi.yaml")
    for methods in hooks["paths"].values():
        op = methods["post"]
        assert op["security"] and all("session" not in auth for auth in op["security"])
        assert "204" in op["responses"]
    public = load("openapi.yaml")
    for path in ("/listings", "/orders", "/conversations", "/favorites"):
        op = public["paths"][path]["get"]
        limit = next(p for p in op["parameters"] if p.get("name") == "limit")
        assert (limit["schema"]["default"], limit["schema"]["maximum"]) == (24, 100)
        assert any(p.get("name") == "cursor" for p in op["parameters"])
