"""Bounded local extraction of supported marketplace wording."""

import re
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal

from kapo_support.adapters import Outcome, ProviderResult

from ..multilingual import PRODUCTS, offline_query

# A number followed by a unit is a quantity ("aspoň 50 koní", "do 10 cm"), not a price.
QUANTITY_UNIT = (
    r"(?:cm|mm|m|km|kg|g|l|ml|gb|tb|mb|mp|kw|w|hz|hp|ps|kon\w*|palc\w*|inch\w*|\"|"
    r"rok\w*|rocn\w*|years?|yrs?|mesiac\w*|months?|tyzd\w*|weeks?|dn\w*|days?|hod\w*|"
    r"hours?|min\w*|ks|kus\w*|pcs|pieces?|%|osob\w*|people|person\w*|deti|kids|x)(?!\w)"
)
MONEY = (
    r"(?:€\s*)?(\d{1,9}(?:[.,]\d{1,2})?)(?!\d|[.,]\d)(?!\s*" + QUANTITY_UNIT + r")"
    r"\s*(?:€|eur\b|euros?\b|євро\b)?"
)
BUDGETS = (
    (
        "price_max_cents",
        0,
        rf"\b(?:up to|at or below|budget|max(?:imum)?|at most|do|najviac|до|не більше|"
        rf"maximaln[ea]|nanajvys|nie (?:drahsi[ae]?|viac) (?:ako|nez)|"
        rf"no (?:more|pricier) than|not (?:more|pricier) than|не дорожче (?:ніж|за))"
        rf"(?: za)?\s+{MONEY}",
    ),
    ("price_max_cents", 0, rf"{MONEY}\s+or less\b"),
    ("price_max_cents", 0, rf"\b(?:raise the limit to|zvys strop na|ceiling of)\s+{MONEY}"),
    (
        "price_max_cents",
        -1,
        rf"\b(?:under|below|less than|cheaper than|pod|menej ako|lacnejsi[ae]? (?:ako|nez)|"
        rf"менше ніж|дешевше ніж)\s+{MONEY}",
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
    # "Môže byť aj použité" allows used items too; it must not become a used-only filter.
    "condition_set": (
        r"any condition|lubovolny stav|bez ohladu na stav|"
        r"(?:moze|mozu) byt (?:aj )?(?:pouzit|nov)[yaeu]|(?:aj|alebo) pouzit[yaeu]|"
        r"(?:nov|pouzit)[yaeu] (?:aj|alebo|ci) (?:nov|pouzit)[yaeu]|nevadi (?:ani )?pouzit[yaeu]|"
        r"new or used|used or new|(?:also|even) used|used is (?:fine|ok|okay)|"
        r"(?:can|could) (?:also )?be used"
    ),
    "color": (
        r"any colou?r|lubovolna farba|na farbe nezalezi|akakolvek farba|"
        r"drop the colou?r requirement|farba uz nie je dolezita"
    ),
    "brand": r"any brand|lubovolna znacka|na znacke nezalezi",
    "geography": r"anywhere|any location|kdekolvek",
}
_AGE_PREFIX = (
    r"(?:(?:only |iba |len )?(?:listings |items |ponuky |inzeraty |veci )?"
    r"(?:pridane |pridanych |pridany |added |listed |posted |published |zverejnene )?"
)
_AGE_SPAN = r"(?:(?:tento|tomto|this|posledny|poslednom|last|za posledny|za|in the last|past) )"
RECENCY = (
    (_AGE_PREFIX + r"(?:dnes|today|za posledny den|in the last day))", 1),
    (_AGE_PREFIX + r"(?:od vcera|since yesterday|yesterday|vcera))", 2),
    (_AGE_PREFIX + _AGE_SPAN + r"?(?:tyzden|tyzdni|week|7 dni|7 days))", 7),
    (_AGE_PREFIX + _AGE_SPAN + r"(?:mesiac|mesiaci|month|30 dni|30 days))", 30),
    (r"(?:recently (?:added|listed|published)|newly listed|nedavno pridane|cerstvo pridane)", 7),
)
RECENT_DAYS = re.compile(
    r"\b(?:(?:only |iba |len )?(?:listings |items |ponuky |inzeraty )?"
    r"(?:pridane |added |listed |posted |published )?"
    r"(?:za |in the )?(?:poslednych|posledne|last|past) (\d{1,3}) (?:dni|dnoch|days?))\b"
)
ANY_TIME = r"\b(?:any ?time|kedykolvek|bez ohladu na datum|any date|regardless of date)\b"
SAME_ITEM = re.compile(
    r"\b(?:(?:the )?same (?:model|one|item|thing|product)|the same|"
    r"(?:ten |to |tie )?(?:rovnak[yaeu]|ist[yaeu]) (?:model|vec|kus|produkt|typ)|"
    r"ten isty|to iste|tie iste|rovnaky)\b"
)
GENERIC = (
    r"\b(?:veci|vec|veciach|items?|stuff|things?|something|nieco|ponuky|ponuk|inzeraty|"
    r"inzerat|listings?|offers?|tovar)\b"
)


def recency_patch(text):
    """Publication-age filters such as "added this week" or "za posledných 3 dní"."""
    if re.search(ANY_TIME, text):
        return {"published_within_days": None}, re.sub(ANY_TIME, " ", text)
    if match := RECENT_DAYS.search(text):
        days = max(1, min(365, int(match.group(1))))
        return {"published_within_days": days}, text[: match.start()] + " " + text[match.end() :]
    for pattern, days in RECENCY:
        expression = rf"\b{pattern}\b"
        if re.search(expression, text):
            return {"published_within_days": days}, re.sub(expression, " ", text)
    return {}, text


STOP = re.compile(
    r"\b(?:i|am|im|looking|find|show|me|please|want|need|a|an|the|and|for|only|"
    r"hladam|najdi|ukaz|mi|prosim|chcem|potrebujem|iba|len|a|s|so|v|vo|in|with|"
    r"local|na|costing|but|ale|now|teraz|inclusive|vratane|kupeny|bought|by|od|ones|"
    r"still|stale|it|add|pridaj cenu|z|zo|of|from|some|any|nejaky|nejaku|nejake|my|moj|moju)\b"
)
COMPARISON_WORD = re.compile(
    r"\b(?:same|similar|identical|(?:podobn|rovnak|totozn|identick)"
    r"(?:y|a|e|u|ou|ych|ym|emu|ej))\b"
)
SHOPPING_CONTEXT = re.compile(
    r"\b(?:to buy|buy|to get|shop for|si\s+kupit|kupit|kupim|zakupit|zohnat)\b|"
    r"\b(?:for my|my)\s+(?:son|daughter|child|kids?|children|family|partner|"
    r"girlfriend|boyfriend|wife|husband)\b|"
    r"\b(?:pre (?:mojho |moju |moje )?(?:syna|dceru|dieta|deti|rodinu)|"
    r"synovi|dcere|dietatu)\b|"
    r"\b(?:darcek\s+)?pre\s+(?:(?:svoju|svojho|moju|mojho)\s+)?"
    r"(?:priatelku|priatela|partnerku|partnera|manzelku|manzela)\b|"
    r"\b(?:gift for (?:my )?(?:girlfriend|boyfriend|partner)|nieco z|something from)\b|"
    r"\b(?:(?:(?:chcem|chci)\s+)?(?:sa|se)\s+naucit\s+hrat(?:\s+na)?|"
    r"(?:want\s+to\s+)?learn\s+(?:how\s+)?to\s+play|"
    r"(?:хочу\s+)?навчитися\s+грати(?:\s+на)?|"
    r"tak\s+mi|do\s+certa|vyber(?:\s+mi)?|odporuc(?:\s+mi)?|"
    r"pick\s+(?:me|out)|recommend\s+(?:me|some)|підбери(?:\s+мені)?)\b|"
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


def restore_spelling(text, original):
    """Keep the buyer's spelling after matching filters on folded text."""
    spelling = {}
    for word in re.findall(r"[\w-]+", original.lower()):
        spelling.setdefault(folded(word), word)
    return re.sub(r"[\w-]+", lambda match: spelling.get(match[0], match[0]), text)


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
    recency, remaining = recency_patch(remaining)
    patch.update(recency)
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
        message = offline_query(message)
        text = folded(message)
        categories = prior_criteria.get("categories", {})
        label = " ".join(text.split()).strip(" .!?")
        for category_id, category in categories.items():
            if any(
                label and label == folded(offline_query(name))
                for name in category["labels"].values()
            ):
                return ProviderResult(
                    Outcome.SUCCEEDED,
                    datetime.now(UTC),
                    value={"query": "", "patch": {"category": category_id}, "clarify": False},
                )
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
        recency, text = recency_patch(text)
        patch.update(recency)
        same_item = bool(SAME_ITEM.search(text))
        text = re.sub(GENERIC, " ", SAME_ITEM.sub(" ", text))
        if re.search(r"\b(?:newest|latest|najnovsie|od najnovsich)\b", text):
            patch["sort"] = "newest"
            text = re.sub(r"\b(?:newest|latest|najnovsie|od najnovsich)\b", " ", text)
        if re.search(r"\b(?:sort for me|for you|zorad pre mna)\b", text):
            patch["sort"] = "for_you"
            text = re.sub(r"\b(?:sort for me|for you|zorad pre mna)\b", " ", text)

        conditions = []
        # In a long, conversational message a bare "new" usually describes something
        # else ("the new Spider-Man game"); only an explicit condition becomes a filter.
        chatty = len(text.split()) >= 8
        bare_new = r"new(?! balance\b)|novy|nova|nove|novu"
        explicit_new = (
            r"brand new|(?:in )?new condition|unused|unopened|v novom stave|"
            r"nepouzit\w*|nerozbalen\w*|uplne nov[yaeu]"
        )
        for value, words in (
            (
                "used",
                r"used(?! to\b)|second[- ]hand|z druhej ruky|pouzit[yaeu]|jazden[yaeu]",
            ),
            ("new", explicit_new if chatty else f"{explicit_new}|{bare_new}"),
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
        # In a conversational message a category word is usually context ("a dog for my
        # kids", "practise at home"), not a request to browse that category only; it stays
        # in the query for retrieval instead of becoming a hard filter.
        explicit_category = re.search(r"\b(?:categor\w*|kategori\w*|категорі\w*)\b", text)
        if len(hits) == 1 and (not chatty or explicit_category):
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
        text_all = COMPARISON_WORD.sub(" ", text)
        parts = EXAMPLE_PHRASE.split(SHOPPING_CONTEXT.sub(" ", text), maxsplit=1)
        text = STOP.sub(" ", COMPARISON_WORD.sub(" ", parts[-1]))
        if len(parts) == 2 and not re.search(r"\w", text):
            text = STOP.sub(" ", COMPARISON_WORD.sub(" ", parts[0]))
        query = restore_spelling(" ".join(re.findall(r"[\w-]+", text)), message)
        product_words = set(query.split())
        if len(product_words) == 1 and product_words <= PRODUCTS.keys():
            query = next(iter(product_words))
        prior_query = prior_criteria.get("prior_query", "")
        if not query and "category" not in patch and not same_item and not prior_query:
            # A request that names a purpose or a recipient but no product ("a gift for my
            # girlfriend") is still a search: keep the buyer's words for retrieval.
            terms = re.findall(r"[\w-]+", STOP.sub(" ", text_all))
            query = restore_spelling(" ".join(terms), message)
        # "The same mouse" names a product. Only bare references need the prior query.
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

    def interpret_search(self, message, prior_criteria, locale, *, original_message=None):
        if proposal := quick_search(message, prior_criteria):
            return ProviderResult(Outcome.SUCCEEDED, datetime.now(UTC), value=proposal)
        local = self.fallback.interpret_search(message, prior_criteria, locale)
        # The deterministic interpreter extracts every structured filter and keeps the
        # remaining words for indexed and semantic retrieval. Only a request it cannot
        # interpret is worth a bounded local-model call.
        if local.outcome == Outcome.SUCCEEDED and not local.value["clarify"]:
            return local
        result = self.primary.interpret_search(original_message or message, prior_criteria, locale)
        if result.outcome == Outcome.SUCCEEDED:
            return result
        return local
