"""Measure KAPO retrieval and extraction on the published bilingual synthetic fixture."""

import argparse
import json
import os
import sys
from math import log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

import django
from django.core.management import call_command

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "search_cases.json"
LABELS = {
    "transport": {"en": "Cars, motorbikes & transport", "sk": "Auto, moto a doprava"},
    "beauty": {"en": "Beauty & health", "sk": "Krása a zdravie"},
    "music": {"en": "Musical instruments", "sk": "Hudobné nástroje"},
    "bike": {"en": "Bicycles", "sk": "Bicykle"},
    "phone": {"en": "Mobile phones", "sk": "Mobilné telefóny"},
    "chair": {"en": "Chairs", "sk": "Stoličky"},
    "camera": {"en": "Cameras", "sk": "Fotoaparáty"},
}
FIELDS = {
    "min_cents": "price_min_cents",
    "max_cents": "price_max_cents",
    "attributes": "validated_attributes",
}


def identifier(label):
    return uuid5(NAMESPACE_URL, "kapo-evaluation/" + label)


def expected_fields(row):
    values = {}
    for field, value in row.items():
        if field == "category":
            values[field] = identifier(value)
        elif field == "condition":
            values["condition_set"] = [value]
        elif field == "fulfillment":
            values[value] = True
        else:
            values[FIELDS.get(field, field)] = value
    return values


def scores(ids, expected, k=5):
    selected = ids[:k]
    relevant = len(set(selected) & expected)
    dcg = sum(int(pk in expected) / log2(i + 2) for i, pk in enumerate(selected))
    ideal = sum(1 / log2(i + 2) for i in range(min(k, len(expected))))
    return (
        relevant / k,
        relevant / len(expected) if expected else float(not selected),
        dcg / ideal if ideal else float(not selected),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="")
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--timeout", type=int, default=8)
    parser.add_argument("--multi-turn", action="store_true")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument(
        "--noise", type=int, default=0, help="Additional irrelevant indexed listings"
    )
    parser.add_argument(
        "--indexed", action="store_true", help="Use the maintained projection scope"
    )
    parser.add_argument("--verbose", action="store_true", help="Print mismatches to stderr")
    args = parser.parse_args()
    os.environ.update(
        APP_ENV="test",
        DJANGO_SETTINGS_MODULE="kapo.settings",
        AI_SEARCH_LOCAL_SQLITE=":memory:",
        AI_SEARCH_SERVICE_SECRET="synthetic-evaluation-no-credentials",
    )
    django.setup()
    from datetime import timedelta

    from django.utils import timezone
    from kapo.conversations import CRITERIA_FIELDS, refine
    from kapo.indexing import ListingSnapshot, reconcile
    from kapo.models import SearchCriteria, SearchSession
    from kapo.providers.offline import OfflineSearch, folded
    from kapo.providers.ollama import Ollama
    from kapo_support.http import ApiProblem

    call_command("migrate", verbosity=0)
    fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    catalog = {}
    categories = {
        str(identifier(label)): {"labels": labels, "attributes": {}}
        for label, labels in LABELS.items()
    }
    snapshots = []
    for listing in fixture["catalog"]:
        key = listing["id"]
        category = listing["category"]
        attributes = listing["attributes"]
        pk, category_id = identifier(key), identifier(category)
        for name, value in attributes.items():
            kind = {str: "string", int: "integer", bool: "boolean", float: "number"}[type(value)]
            categories[str(category_id)]["attributes"][name] = {"type": kind}
        title = listing.get(
            "title", " ".join([listing["brand"] or "", listing["color"] or "", category, key])
        )
        catalog[pk] = {"title": title, **listing}
        snapshots.append(
            ListingSnapshot(
                listing_id=pk,
                source_version=listing["approved_revision"],
                approved_revision_id=identifier(key + "/approved"),
                category=category_id,
                title=title,
                description=listing.get(
                    "description", " ".join(f"{name} {value}" for name, value in attributes.items())
                ),
                price_cents=listing["price_cents"],
                condition=listing["condition"],
                color=listing["color"] or "",
                brand=listing["brand"] or "",
                shipping=listing["fulfillment"] == "shipping",
                pickup=listing["fulfillment"] == "pickup",
                geography=listing["geography"],
                verified_attributes=attributes,
                eligible=listing["eligible"],
                created_at=timezone.now() - timedelta(days=listing.get("age_days", 0)),
            )
        )
    for i in range(args.noise):
        key = f"noise-{i}"
        pk = identifier(key)
        catalog[pk] = {"title": f"Oak bookshelf {i}", "geography": "", "eligible": True}
        snapshots.append(
            ListingSnapshot(
                pk,
                1,
                identifier(key + "/approved"),
                identifier("chair"),
                title=catalog[pk]["title"],
                description="Bookshelf from a home office",
                price_cents=5000,
                eligible=True,
                created_at=timezone.now(),
            )
        )
    reconcile(snapshots)
    default = SearchCriteria()
    eligible = {pk for pk, listing in catalog.items() if listing["eligible"]}
    actor = identifier("owner")
    model = Ollama(args.ollama, args.model, timeout=args.timeout) if args.model else OfflineSearch()
    rows = []
    sessions = {}
    for case in fixture["searches"][: args.samples] * args.repeat:
        session = SearchSession.objects.create(
            owner_user_id=actor,
            locale=case["locale"],
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        expected = {identifier(key) for key in case["exact"]}
        expected_criteria = expected_fields(case["criteria"])
        start = perf_counter()
        try:
            result = refine(
                session.pk,
                user_id=actor,
                guest_hash=None,
                if_match="0",
                message=case["message"],
                model=model,
                category_rules=lambda pk: categories.get(str(pk), {}).get("attributes"),
                categories=categories,
                inventory_ids=None if args.indexed else eligible,
            )
        except ApiProblem as error:
            if error.status != 503:
                raise
            result = None
        elapsed = (perf_counter() - start) * 1000
        sessions[case["id"]] = (session.pk, result, case["locale"])
        ids = result.exact_listing_ids if result and not result.clarification else ()
        if args.verbose and set(ids) != expected:
            names = {identifier(item["id"]): item["id"] for item in fixture["catalog"]}
            print(
                case["id"],
                "missing",
                sorted(names.get(pk, "?") for pk in expected - set(ids)),
                "extra",
                sorted(names.get(pk, "noise") for pk in set(ids) - expected),
                "query",
                result.query if result else None,
                file=sys.stderr,
            )
        baseline = [
            pk
            for pk, item in catalog.items()
            if pk in eligible
            and (
                case["message"].casefold() in item["title"].casefold()
                or case["message"].casefold() in item["geography"].casefold()
            )
        ]
        actual = {
            field: getattr(result.criteria, field) if result and not result.clarification else None
            for field in CRITERIA_FIELDS
        }
        criteria_exact = bool(result and not result.clarification)
        for field in CRITERIA_FIELDS:
            wanted = expected_criteria.get(field, getattr(default, field))
            observed = actual[field]
            if isinstance(wanted, str) and isinstance(observed, str):
                observed, wanted = folded(observed), folded(wanted)
            criteria_exact &= observed == wanted
        rows.append(
            {
                "locale": case["locale"],
                "search": scores(ids, expected),
                "at_10": scores(ids, expected, k=10),
                "top_required": int("first" in case),
                "top_correct": int(
                    "first" in case and bool(ids) and ids[0] == identifier(case["first"])
                ),
                "baseline": scores(baseline, expected),
                "exact": criteria_exact,
                "invalid_matches": len(set(ids) - expected),
                "fabricated": len(set(ids) - eligible),
                "returned": len(ids),
                "failed": result is None,
                "clarified": bool(result and result.clarification),
                "ms": elapsed,
            }
        )
    if not rows:
        parser.error("Choose at least one sample.")
    report = {}
    for locale in ("all", "sk", "en"):
        selected = [r for r in rows if locale == "all" or r["locale"] == locale]
        if not selected:
            continue
        report[locale] = {
            "cases": len(selected),
            "recall_ndcg_at_10": [
                round(mean(r["at_10"][index] for r in selected), 4) for index in (1, 2)
            ],
            "extraction_exact": round(mean(r["exact"] for r in selected), 4),
            "search_p_r_ndcg_at_5": [
                round(mean(values), 4)
                for values in zip(*(r["search"] for r in selected), strict=True)
            ],
            "baseline_p_r_ndcg_at_5": [
                round(mean(values), 4)
                for values in zip(*(r["baseline"] for r in selected), strict=True)
            ],
            **{
                field: sum(r[field] for r in selected)
                for field in (
                    "invalid_matches",
                    "fabricated",
                    "returned",
                    "failed",
                    "clarified",
                    "top_required",
                    "top_correct",
                )
            },
            "p50_ms": round(median(r["ms"] for r in selected), 2),
            "p95_ms": round(sorted(r["ms"] for r in selected)[(95 * len(selected) - 1) // 100], 2),
        }
    followups = {}
    if args.multi_turn:
        for case in fixture["multi_turn"] * args.repeat:
            saved = sessions.get(case["initial"])
            if saved is None:
                continue
            session_id, initial, locale = saved
            group = followups.setdefault(locale, {"cases": 0, "exact_sets": 0, "clarified": 0})
            group["cases"] += 1
            if initial is None:
                continue
            source = SearchSession.objects.get(pk=session_id)
            session = SearchSession.objects.create(
                owner_user_id=actor,
                locale=locale,
                expires_at=source.expires_at,
                context=source.context,
                criteria_version=initial.version,
            )
            if initial.version:
                SearchCriteria.objects.create(
                    session=session,
                    version=initial.version,
                    **{field: getattr(initial.criteria, field) for field in CRITERIA_FIELDS},
                )
            try:
                result = refine(
                    session.pk,
                    user_id=actor,
                    guest_hash=None,
                    if_match=str(initial.version),
                    message=case["message"],
                    model=model,
                    category_rules=lambda pk: categories.get(str(pk), {}).get("attributes"),
                    categories=categories,
                    inventory_ids=None if args.indexed else eligible,
                )
            except ApiProblem as error:
                if error.status != 503:
                    raise
                continue
            group["clarified"] += int(bool(result.clarification))
            group["exact_sets"] += int(
                set(result.exact_listing_ids) == {identifier(key) for key in case["exact"]}
            )
    print(
        json.dumps(
            {
                "provider": args.model or "offline",
                "catalog_size": len(catalog),
                "results": report,
                "followups": followups,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
