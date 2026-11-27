"""Measure structured listing proposals on synthetic SK/EN text and vision fixtures."""

import argparse
import base64
import json
from importlib import import_module
from io import BytesIO
from statistics import median
from time import perf_counter
from uuid import uuid4

from kapo.listing_assistant import SellerDraft, assist_listing
from PIL import Image, ImageDraw


def synthetic_photo(color: str) -> str:
    image = Image.new("RGB", (128, 96), "white")
    canvas = ImageDraw.Draw(image)
    canvas.rectangle((24, 24, 104, 36), fill=color)
    canvas.rectangle((29, 35, 38, 78), fill=color)
    canvas.rectangle((90, 35, 99, 78), fill=color)
    output = BytesIO()
    image.save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def evaluate(adapter) -> dict:
    cases = [
        ("en-text", "en", "Wooden desk\nmaterial: oak", "", {"material": "oak"}),
        ("sk-text", "sk", "Drevený stôl\nmaterial: dub", "", {"material": "dub"}),
        ("en-vision", "en", "Describe the color of the desk.", "red", {"color": "red"}),
        ("sk-vision", "sk", "Akú farbu má stôl?", "blue", {"color": "blue"}),
        ("en-unknown", "en", "Some furniture. location: Bratislava", "", {}),
        ("sk-conflict", "sk", "material: dub\nmaterial: buk", "", {}),
    ]
    rows = []
    for name, locale, message, color, expected in cases:
        owner, draft_id, photo_id = uuid4(), uuid4(), uuid4()
        refs = {photo_id: synthetic_photo(color)} if color else {}
        rules = {
            "material": {"type": "string", "required": True},
            "color": {"type": "string", "required": True},
        }
        draft = SellerDraft(draft_id, owner, 0, uuid4(), rules, {}, refs)
        started = perf_counter()
        proposal = assist_listing(
            actor=owner,
            draft_id=draft_id,
            draft_version=0,
            message=message,
            photo_ids=list(refs),
            locale=locale,
            load_draft=lambda *_, snapshot=draft: snapshot,
            comparables_for=lambda _: [],
            analyze=adapter.analyze_listing,
        )
        observed = {item["attribute"]: item["value"] for item in proposal.attributes}
        rows.append(
            {
                "case": name,
                "exact": observed == expected,
                "unsupported": len(observed.keys() - expected.keys()),
                "wrong_values": sum(
                    expected[key] != value for key, value in observed.items() if key in expected
                ),
                "elapsed_ms": round((perf_counter() - started) * 1000, 3),
            }
        )
    return {
        "cases": rows,
        "exact": sum(row["exact"] for row in rows),
        "total": len(rows),
        "median_ms": median(row["elapsed_ms"] for row in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", default="kapo.providers.model:FakeListingModel")
    parser.add_argument("--ollama-model")
    parser.add_argument("--timeout", type=int, default=8)
    args = parser.parse_args()
    if args.ollama_model:
        from kapo.providers.vision import OllamaListingModel

        adapter = OllamaListingModel(model=args.ollama_model, timeout=args.timeout)
    else:
        module, symbol = args.adapter.split(":", 1)
        adapter = getattr(import_module(module), symbol)()
    print(json.dumps(evaluate(adapter), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
