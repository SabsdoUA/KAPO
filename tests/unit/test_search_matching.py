"""Word matching and seller extraction rules behind AI search and listing assistance."""

import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def kapo():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search"
    with pytest.MonkeyPatch.context() as monkeypatch:
        # Every service ships a "kapo" package; import the AI Search one in isolation.
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return {
            "lexical": importlib.import_module("kapo.lexical"),
            "model": importlib.import_module("kapo.providers.model"),
            "offline": importlib.import_module("kapo.providers.offline"),
            "ollama": importlib.import_module("kapo.providers.ollama"),
        }


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("konzola", "konzolu"),
        ("stolicka", "stolickou"),
        ("herna", "hernu"),
        ("auto", "auta"),
        ("phone", "phones"),
        ("kabelka", "kabelku"),
    ],
)
def test_inflections_of_one_word_match(kapo, query, word):
    assert kapo["lexical"].same_word(query, word)


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("steinway", "steiff"),
        ("stolicka", "stolik"),
        ("auto", "autodeacku"),
        ("16", "160"),
        ("ps5", "ps4"),
    ],
)
def test_different_words_and_model_numbers_do_not_match(kapo, query, word):
    assert not kapo["lexical"].same_word(query, word)


@pytest.mark.parametrize(
    ("message", "days"),
    [
        ("pridané dnes", 1),
        ("only listings added this week", 7),
        ("za posledných 3 dní", 3),
        ("listed in the last 14 days", 14),
        ("tento mesiac", 30),
    ],
)
def test_publication_age_is_a_filter(kapo, message, days):
    offline = kapo["offline"]
    patch, rest = offline.recency_patch(offline.folded(message))
    assert patch == {"published_within_days": days}
    assert not rest.strip()


def test_seller_prose_proposals_quote_the_seller(kapo):
    text = "Predám dubový stôl. Šírka 120 cm, výška nastaviteľná. Materiál: wood"
    rules = {
        "width_cm": {"type": "integer"},
        "material": {"type": "string", "allowed": ["wood", "metal"]},
        "weight_kg": {"type": "integer"},
    }
    result = kapo["model"].ExplicitAttributeExtractor().analyze_listing([], text, rules)
    proposals = {row["attribute"]: row for row in result.value["proposed_attributes"]}
    assert proposals["width_cm"]["value"] == 120
    assert proposals["width_cm"]["evidence"]["quote"] in text
    assert proposals["material"]["value"] == "wood"
    assert "weight_kg" not in proposals


def test_seller_prose_skips_ambiguous_values(kapo):
    text = "Width 120 cm, or 140 cm with the extension. Wood or metal legs."
    rules = {
        "width_cm": {"type": "integer"},
        "material": {"type": "string", "allowed": ["wood", "metal"]},
    }
    result = kapo["model"].ExplicitAttributeExtractor().analyze_listing([], text, rules)
    assert result.value["proposed_attributes"] == []


@pytest.mark.parametrize(
    ("message", "patch"),
    [
        ("hľadám traktor na pole, aspoň 50 koní", {}),
        ("štiepkovač do 10 cm", {}),
        ("pre syna, má 12 rokov", {}),
        ("konzola do 700 eur", {"price_max_cents": 70000}),
        ("notebook najviac za 500", {"price_max_cents": 50000}),
    ],
)
def test_quantities_with_units_are_not_prices(kapo, message, patch):
    budget, ambiguous, _ = kapo["offline"].budget_patch(kapo["offline"].folded(message))
    assert budget == patch and not ambiguous


def test_new_in_a_long_message_is_not_a_condition_filter(kapo):
    search = kapo["offline"].OfflineSearch()
    chatty = "I want to play the new Spider-Man 2 but my laptop has no graphics card"
    assert "condition_set" not in search.interpret_search(chatty, {}, "en").value["patch"]
    short = search.interpret_search("new desk lamp", {}, "en").value
    assert short["patch"]["condition_set"] == ["new"]
    explicit = "I need a desk lamp for my study, it should be brand new please"
    assert search.interpret_search(explicit, {}, "en").value["patch"]["condition_set"] == ["new"]


def test_a_category_word_in_a_conversational_message_is_not_a_filter(kapo):
    search = kapo["offline"].OfflineSearch()
    context = {"categories": {"kids": {"labels": {"en": "Kids", "sk": "Detský tovar"}}}}
    chatty = "a dog for my kids, they have been asking for one for years"
    value = search.interpret_search(chatty, context, "en").value
    assert "category" not in value["patch"] and "dog" in value["query"]
    assert (
        search.interpret_search("kids up to 20 eur", context, "en").value["patch"]["category"]
        == "kids"
    )


@pytest.mark.parametrize(
    "message",
    ["I want to buy a gift for my girlfriend", "darček pre kamarátku na narodeniny do 50 eur"],
)
def test_a_purpose_without_a_product_is_still_a_search(kapo, message):
    value = kapo["offline"].OfflineSearch().interpret_search(message, {}, "en").value
    assert not value["clarify"] and value["query"]


def test_model_judgment_rates_every_listed_code(kapo, monkeypatch):
    ollama = kapo["ollama"]
    monkeypatch.setitem(ollama._COOLDOWN, "until", 0.0)
    client = ollama.Ollama("http://ollama:11434", "qwen3.5:9b", timeout=5)
    listings = [("L1", "Lipstick"), ("L2", "Handbag"), ("L3", "Lawn mower"), ("L4", "Necklace")]
    sent = {}

    def post(path, payload, **kwargs):
        sent.update(payload)
        return {"done_reason": "stop", "message": {"content": sent["answer"]}}

    monkeypatch.setattr(client, "_post", post)
    sent["answer"] = '{"need": "a gift", "verdicts": ["maybe", "good", "no", "good"]}'
    result = client.judge_listings("gift", listings)
    assert result.value == {"good": ["L2", "L4"], "maybe": ["L1"]}
    verdicts = sent["format"]["properties"]["verdicts"]
    assert verdicts["minItems"] == verdicts["maxItems"] == 4
    # A missing verdict or one outside the allowed values is not a usable answer.
    for answer in (
        '{"need": "a gift", "verdicts": ["good", "no", "no"]}',
        '{"need": "a gift", "verdicts": ["good", "yes", "no", "no"]}',
    ):
        sent["answer"] = answer
        monkeypatch.setitem(ollama._COOLDOWN, "until", 0.0)
        assert client.judge_listings("gift", listings).error_code == "MODEL_UNAVAILABLE"


def test_listing_search_words_stream_and_yield_to_buyers(kapo, monkeypatch):
    ollama = kapo["ollama"]
    answer = '{"en": ["puppy", "family dog"], "sk": ["šteňa", "šteňa"]}'
    lines = [
        json.dumps({"message": {"content": answer[:20]}, "done": False}).encode() + b"\n",
        json.dumps({"message": {"content": answer[20:]}, "done": False}).encode() + b"\n",
        json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop"}).encode(),
    ]
    state = {"closed": 0, "sent": None}

    class Response:
        status = 200

        def __init__(self):
            self.lines = iter(lines)

        def readline(self, limit):
            return next(self.lines, b"")

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, body, headers):
            state["sent"] = json.loads(body)

        def getresponse(self):
            return Response()

        def close(self):
            state["closed"] += 1

    monkeypatch.setattr(ollama, "HTTPConnection", Connection)
    client = ollama.Ollama("http://ollama:11434", "qwen3.5:9b", timeout=5)
    tags = client.listing_tags("Pes", "Predám šteniatko.", yield_to=lambda: False)
    assert tags == {"en": ["puppy", "family dog"], "sk": ["šteňa"]}
    assert state["sent"]["stream"] is True
    assert set(state["sent"]["format"]["required"]) == {"en", "sk"}
    # A buyer's search stops the background request at once.
    clock = iter(range(0, 100, 2))
    monkeypatch.setattr(ollama, "monotonic", lambda: next(clock))
    assert client.listing_tags("Pes", "Predám šteniatko.", yield_to=lambda: True) is None
    assert state["closed"] == 2


def test_slow_or_busy_model_falls_back_without_a_long_pause(kapo, monkeypatch):
    ollama = kapo["ollama"]
    monkeypatch.setitem(ollama._COOLDOWN, "until", 0.0)
    client = ollama.Ollama("http://ollama:11434", "qwen3.5:9b", timeout=5)

    def busy(*args, **kwargs):
        raise ollama.ModelBusy

    monkeypatch.setattr(client, "_post", busy)
    assert client.judge_listings("gift", [("L1", "Lipstick")]).error_code == "MODEL_BUSY"
    assert ollama._COOLDOWN["until"] == 0.0

    def slow(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(client, "_post", slow)
    now = ollama.monotonic()
    assert client.judge_listings("gift", [("L1", "Lipstick")]).error_code == "MODEL_TIMEOUT"
    assert now < ollama._COOLDOWN["until"] <= now + ollama.TIMEOUT_COOLDOWN_SECONDS + 1
