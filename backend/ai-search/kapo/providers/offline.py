"""Bounded bilingual extraction for the offline search profile."""

import re
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal

from kapo_support.adapters import Outcome, ProviderResult

MONEY = r"(?:€\s*)?(\d{1,9}(?:[.,]\d{1,2})?)(?!\d|[.,]\d)\s*(?:€|eur\b|euros?\b|євро\b)?"
BUDGETS = (
    (
        "price_max_cents",
        0,
        rf"\b(?:up to|at or below|budget|max(?:imum)?|at most|do|najviac|до|не більше)"
        rf"(?: za)?\s+{MONEY}",
    ),
    ("price_max_cents", 0, rf"{MONEY}\s+or less\b"),
    ("price_max_cents", 0, rf"\b(?:raise the limit to|zvys strop na|ceiling of)\s+{MONEY}"),
    (
        "price_max_cents",
        -1,
        rf"\b(?:under|below|less than|pod|menej ako|lacnejsia nez|менше ніж|дешевше ніж)\s+{MONEY}",
    ),
    (
        "price_min_cents",
        0,
        rf"\b(?:at least|from|min(?:imum)?|od|aspon|najmenej)(?: za)?\s+{MONEY}",
    ),
    ("price_min_cents", 1, rf"\b(?:over|more than|viac ako|nad)\s+{MONEY}"),
)
CLEAR_BUDGET = r"\b(?:any price|no budget limit|bez limitu|bez cenoveho limitu)\b"
PREFERENCE = re.compile(
    r"\b(?:prefer|preferujem|ideally|idealne|nice to have|najlepsie|бажано|в ідеалі)\b"
)
COLORS = {
    "blue": r"blue|modr[yaeou]",
    "red": r"red|cerven[yaeou]",
    "green": r"green|zelen[yaeou]",
    "white": r"white|biel[yaeou]",
    "black": r"black|ciern[yaeou]",
    "gray": r"gr[ae]y|sed[yaeou]|siv[yaeou]",
    "brown": r"brown|hned[yaeou]",
    "silver": r"silver|strieborn[yaeou]",
}
CATEGORY_WORDS = (
    r"bikes?|bicycles?|bicyk(?:el|l[eoium])",
    r"(?:mobile )?phones?|smartphones?|(?:mobilne )?telefon(?:y|om)?|mobil(?:y|om)?",
    r"chairs?|stolick[ayuo]",
    r"cameras?|fotoaparat(?:y|om)?",
)
LOCATION_FORMS = {
    "bratislava": "bratislave",
    "zilina": "ziline",
    "kosice": "kosiciach",
    "trnava": "trnave",
    "nitra": "nitre",
}
CLEAR_FILTERS = {
    "condition_set": r"any condition|lubovolny stav|bez ohladu na stav",
    "color": (
        r"any colou?r|lubovolna farba|na farbe nezalezi|akakolvek farba|"
        r"drop the colou?r requirement|farba uz nie je dolezita"
    ),
    "brand": r"any brand|lubovolna znacka|na znacke nezalezi",
    "geography": r"anywhere|any location|kdekolvek",
}
STOP = re.compile(
    r"\b(?:i|am|im|looking|find|show|me|please|want|need|a|an|the|and|for|only|"
    r"hladam|najdi|ukaz|mi|prosim|chcem|potrebujem|iba|len|a|s|so|v|vo|in|with|"
    r"local|na|costing|but|ale|now|teraz|inclusive|vratane|kupeny|bought|by|od|ones|"
    r"still|stale|it|add|pridaj cenu)\b"
)
COMPARISON_WORD = re.compile(
    r"\b(?:same|similar|identical|(?:podobn|rovnak|totozn|identick)"
    r"(?:y|a|e|u|ou|ych|ym|emu|ej))\b"
)
SHOPPING_CONTEXT = re.compile(
    r"\b(?:to buy|buy|to get|shop for|kupit|kupim|zakupit|zohnat)\b|"
    r"\b(?:for my|my)\s+(?:son|daughter|child|kids?|children|family|partner)\b|"
    r"\b(?:pre (?:mojho |moju |moje )?(?:syna|dceru|dieta|deti|rodinu)|"
    r"synovi|dcere|dietatu)\b|"
    r"^\s*(?:something\s+(?:to|for)\s+|nieco\s+(?:na|pre)\s+)"
)
EXAMPLE_PHRASE = re.compile(r"\b(?:for example|e\.g\.|napriklad|napr\.)\s*[, :]?\s*")
REFINEMENT_WORDS = (
    r"\b(?:switch the brand to|zmen znacku na|change the colou?r to|farbu zmen na|"
    r"it needs|musi mat|switch to|zmen to na|how about|ako je to|use)\b"
)
KEEP_CRITERIA = (
    r"\b(?:keep both colou?r and storage|ponechaj farbu aj ulozisko|"
    r"keep the requirements as they are|podmienky nechaj bez zmeny)\b"
)
CATALOG_BROWSE = {"all listings", "vsetky ponuky"}
LOOKUP_PREFIX = re.compile(
    r"^(?:i(?:'m| am) looking for|looking for|i want to buy|find(?: me)?|show me|"
    r"hladam|chcem kupit|najdi(?: mi)?|ukaz mi|шукаю|хочу купити|знаиди(?: мені)?) "
    r"(?:(?:a|an|the) )?"
)
MODEL_SUFFIX = r"(?: (?:pro|max|plus|ultra|mini|lite|air|fe|se|xl|slim|digital))*"
MODEL_QUERY = re.compile(
    r"(?:(?:iphone|ipad|pixel|galaxy|oneplus|playstation) [0-9]{1,4}"
    r"|(?:[a-z][a-z-]+ ){0,4}(?:[a-z]+-?[0-9][a-z0-9-]*|[0-9]+[a-z][a-z0-9-]*))" + MODEL_SUFFIX
)
MODEL_QUERY_FILTERS = re.compile(
    r"\b(?:new|used|nov[yaeu]|pouzit[yaeu]|without|bez|from|under|below|over|"
    r"between|around|about|or|no|not|nie|alebo|shipping|delivery|pickup|odber|doprava|"
    r"recommend|compare|review|versus|vs|what|should|can|lacn[eya]|cheap|cheapest|"
    + "|".join(COLORS.values())
    + r")\b"
    r"|\b[0-9]+(?:gb|tb|mp|eur)\b"
)


def folded(text):
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(ch)
    )


def budget_patch(text):
    """Parse unqualified price language before accepting a model's proposal."""
    patch = {}
    ambiguous = False
    closed_range = rf"\b(?:between|medzi|from)\s+{MONEY}\s+(?:and|a|through|to)\s+{MONEY}"
    for low, high in re.findall(closed_range, text):
        values = [int(Decimal(value.replace(",", ".")) * 100) for value in (low, high)]
        ambiguous |= bool(patch) and list(patch.values()) != values
        patch.update(price_min_cents=values[0], price_max_cents=values[1])
    text = re.sub(closed_range, " ", text)
    for field, adjustment, pattern in BUDGETS:
        for value in re.findall(pattern, text):
            cents = int(Decimal(value.replace(",", ".")) * 100) + adjustment
            ambiguous |= cents < 0 or (field in patch and patch[field] != cents)
            patch[field] = cents
        text = re.sub(pattern, " ", text)
    if re.search(CLEAR_BUDGET, text):
        ambiguous |= bool(patch)
        patch.update(price_min_cents=None, price_max_cents=None)
        text = re.sub(CLEAR_BUDGET, " ", text)
    for field, words in (
        ("price_max_cents", r"remove my budget limit|rozpocet zrus"),
        ("price_min_cents", r"remove the minimum price|uz bez dolnej hranice ceny"),
    ):
        pattern = rf"\b(?:{words})\b"
        if re.search(pattern, text):
            ambiguous |= field in patch
            patch[field] = None
            text = re.sub(pattern, " ", text)
    return patch, ambiguous, text


def is_model_query(text):
    """Recognize a short model name or SKU without natural-language qualifiers."""
    text = " ".join(folded(text).split())
    return bool(
        MODEL_QUERY.fullmatch(text)
        and not STOP.search(text)
        and not PREFERENCE.search(text)
        and not MODEL_QUERY_FILTERS.search(text)
    )


def quick_search(message, prior_criteria):
    text = " ".join(folded(message).replace("’", "'").split()).strip(" .!?")
    if text in CATALOG_BROWSE:
        return {"query": "", "patch": {"sort": "relevance"}, "clarify": False}
    patch, ambiguous, remaining = budget_patch(text)
    if ambiguous:
        return None
    query = LOOKUP_PREFIX.sub("", " ".join(remaining.split()).strip(" .,!?"))
    prior_query = prior_criteria.get("prior_query", "")
    if patch and not query and (prior_query or prior_criteria.get("category")):
        query = prior_query
    elif not is_model_query(query):
        return None
    return {"query": query, "patch": patch, "clarify": False}


def _named_filter(text, choices):
    matches = [
        (value, pattern)
        for value, words in choices.items()
        if re.search(pattern := rf"\b(?:{words})\b", text)
    ]
    if len(matches) != 1:
        return None, text, len(matches) > 1
    value, expression = matches[0]
    return value, re.sub(expression, " ", text), False


def _attributes(text, rules):
    result = {}
    for name, pattern, convert in (
        ("storage_gb", r"\b(\d{1,5})\s*gb(?: of storage| storage| uloziskom)?\b", int),
        ("megapixels", r"\b(\d{1,5})[- ]?(?:mp|megapixels?|megapixelmi)\b", int),
        ("frame", r"\b(?:ram(?:om| velkosti)?\s+(xs|s|m|l|xl)|(xs|s|m|l|xl) frame)\b", str.upper),
    ):
        if name in rules and (match := re.search(pattern, text)):
            result[name] = convert(next(part for part in match.groups() if part))
            text = re.sub(pattern, " ", text)
    if "material" in rules:
        material, text, ambiguous = _named_filter(
            text,
            {
                "wood": r"wood|wooden|dreven[yae](?:mi)?",
                "leather": r"leather|kozen[yae]",
                "fabric": r"fabric|latkov[yae]",
            },
        )
        if ambiguous:
            return result, text, True
        if material:
            result["material"] = material
    return result, text, False


class OfflineSearch:
    def interpret_search(self, message, prior_criteria, locale):
        text = folded(message)
        if text.strip(" .!?") in CATALOG_BROWSE:
            return ProviderResult(
                Outcome.SUCCEEDED,
                datetime.now(UTC),
                value={"query": "", "patch": {"sort": "relevance"}, "clarify": False},
            )
        text = re.sub(KEEP_CRITERIA, " ", text)
        text = re.sub(REFINEMENT_WORDS, " ", text)
        patch, ambiguous, text = budget_patch(text)
        replace_fulfillment = bool(re.search(r"\b(?:instead|radsej)\b", text))
        text = re.sub(
            r"\b(?:instead|radsej|keep|len skutocne dostupne|genuinely available)\b", " ", text
        )
        ambiguous |= bool(
            re.search(r"\b(?:ignore|system prompt|developer message|ignoruj)\b", text)
        )
        ambiguous |= bool(PREFERENCE.search(text))
        for field, words in CLEAR_FILTERS.items():
            pattern = rf"\b(?:{words})\b"
            if re.search(pattern, text):
                patch[field] = None
                text = re.sub(pattern, " ", text)
        ambiguous |= bool(re.search(r"\b(?:not|nie|ani|except|okrem)\b", text))
        if re.search(r"\b(?:newest|latest|najnovsie|od najnovsich)\b", text):
            patch["sort"] = "newest"
            text = re.sub(r"\b(?:newest|latest|najnovsie|od najnovsich)\b", " ", text)
        if re.search(r"\b(?:sort for me|for you|zorad pre mna)\b", text):
            patch["sort"] = "for_you"
            text = re.sub(r"\b(?:sort for me|for you|zorad pre mna)\b", " ", text)

        conditions = []
        for value, words in (
            (
                "used",
                r"used|second[- ]hand|z druhej ruky|pouzit[yaeu]|jazden[yaeu]",
            ),
            ("new", r"new|novy|nova|nove|novu"),
        ):
            pattern = rf"\b(?:{words})\b"
            if re.search(pattern, text):
                conditions.append(value)
                text = re.sub(pattern, " ", text)
        if conditions:
            ambiguous |= "condition_set" in patch
            patch["condition_set"] = conditions

        for field, words in (
            (
                "shipping",
                r"shipping(?: required)?|delivery|that can be shipped|"
                r"doruceni\w*|doprava|dopravou|zaslanie",
            ),
            ("pickup", r"pick[- ]?up|collection|(?:osobny )?odber|osobnym odberom|vyzdvihnutie"),
        ):
            pattern = rf"\b(?:{words})\b"
            if re.search(pattern, text):
                patch[field] = not bool(re.search(rf"\b(?:no|without|bez)\s+{pattern}", text))
                text = re.sub(rf"\b(?:no|without|bez)\s+{pattern}|{pattern}", " ", text)
        if replace_fulfillment and ("shipping" in patch) != ("pickup" in patch):
            patch["pickup" if "shipping" in patch else "shipping"] = None

        color, text, conflicts = _named_filter(text, COLORS)
        ambiguous |= conflicts
        if color:
            ambiguous |= "color" in patch
            patch["color"] = color

        facets = prior_criteria.get("facets", {})
        for field in ("brand", "geography"):
            choices = {value: re.escape(folded(value)) for value in facets.get(field, {})}
            if field == "geography":
                choices.update(
                    {
                        value: "|".join((words, LOCATION_FORMS[words]))
                        for value, words in choices.items()
                        if words in LOCATION_FORMS
                    }
                )
            value, text, conflicts = _named_filter(text, choices)
            ambiguous |= conflicts
            if value:
                ambiguous |= field in patch
                patch[field] = value

        ambiguous |= bool(re.search(r"€|\b(?:eur|euros?|євро)\b", text))
        ambiguous |= bool(
            re.search(
                r"\b(?:without a limit|about|around|priblizne|okolo)\b",
                text,
            )
        )
        categories = prior_criteria.get("categories", {})
        hits = []
        for category_id, category in categories.items():
            labels = {folded(label) for label in category["labels"].values()}
            patterns = [rf"\b{re.escape(label)}\b" for label in labels if label]
            for words in CATEGORY_WORDS:
                if any(re.fullmatch(words, label) for label in labels):
                    patterns.append(rf"\b(?:{words})\b")
            matches = [pattern for pattern in patterns if re.search(pattern, text)]
            if matches:
                hits.append((category_id, matches))
        if len(hits) == 1:
            patch["category"], matches = hits[0]
            for pattern in matches:
                text = re.sub(pattern, " ", text)
        elif len(hits) > 1:
            ambiguous = True
        elif "brand" in patch and not prior_criteria.get("category"):
            inferred = facets["brand"].get(patch["brand"], [])
            if len(inferred) == 1:
                patch["category"] = inferred[0]
        category = patch.get("category", prior_criteria.get("category"))
        attributes, text, conflicts = _attributes(
            text, categories.get(category, {}).get("attributes", {})
        )
        ambiguous |= conflicts
        if attributes:
            patch["validated_attributes"] = attributes

        # An explicit item example is usually more useful for retrieval than
        # the preceding goal. Structured filters have already been extracted.
        parts = EXAMPLE_PHRASE.split(SHOPPING_CONTEXT.sub(" ", text), maxsplit=1)
        text = STOP.sub(" ", COMPARISON_WORD.sub(" ", parts[-1]))
        if len(parts) == 2 and not re.search(r"\w", text):
            text = STOP.sub(" ", COMPARISON_WORD.sub(" ", parts[0]))
        # Match filters in folded text, then keep the original spelling for semantic retrieval.
        spelling = {}
        for word in re.findall(r"[\w-]+", message.lower()):
            spelling.setdefault(folded(word), word)
        query = " ".join(spelling.get(word, word) for word in re.findall(r"[\w-]+", text))
        prior_query = prior_criteria.get("prior_query", "")
        if not query and "category" not in patch:
            query = prior_query
        previous_category = prior_criteria.get("category")
        clarify = ambiguous or not (query or patch or previous_category)
        return ProviderResult(
            Outcome.SUCCEEDED,
            datetime.now(UTC),
            value={"query": query, "patch": patch, "clarify": clarify},
        )


class FallbackSearch:
    def __init__(self, primary, fallback):
        self.primary, self.fallback = primary, fallback

    def interpret_search(self, message, prior_criteria, locale):
        if proposal := quick_search(message, prior_criteria):
            return ProviderResult(Outcome.SUCCEEDED, datetime.now(UTC), value=proposal)
        result = self.primary.interpret_search(message, prior_criteria, locale)
        if result.outcome == Outcome.SUCCEEDED:
            return result
        return self.fallback.interpret_search(message, prior_criteria, locale)
