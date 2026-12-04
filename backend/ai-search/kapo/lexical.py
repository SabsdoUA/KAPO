"""Normalized SK/EN terms shared by projection ingestion and query evaluation."""

import re
from dataclasses import dataclass

from .multilingual import product_words
from .providers.offline import COLORS, folded

PRODUCT_TERMS = {
    "mouse": ("mice", "mys", "mysi", "mysou", "mysiam"),
    "gaming": ("herna", "herny", "herne", "hernu", "hernych", "hernym"),
    "wireless": (
        "bezdrotova",
        "bezdrotovy",
        "bezdrotove",
        "bezdrotovu",
        "bezdrotovych",
        "bezdrotovym",
    ),
    "battery": ("batteries", "bateria", "baterie", "bateriu", "bateriou"),
    "charger": ("nabijacka", "nabijacky", "nabijacku", "nabijackou"),
    "cracked": ("prasknuty", "prasknutym", "prasknuta", "prasknute"),
    "screen": ("display", "displej", "displeja", "displejom", "obrazovka", "obrazovkou"),
    "headphones": ("headset", "sluchadla", "sluchadiel"),
    "sneakers": ("tenisky",),
    "bag": ("bags", "handbag", "handbags", "purse", "purses", "kabelka", "kabelky", "kabelku"),
    "bicycle": ("bike", "bikes", "bicycles", "bicykel", "bicykle"),
}
ALIASES = {alias: name for name, forms in PRODUCT_TERMS.items() for alias in forms}
WOMENS_BAG = r"(?:bags?|handbags?|purses?|kabelk[ayu]|task[ayu])"
WOMENS = r"(?:women(?:['’ ]?s)?|ladies['’]?|damsk[aeu])"
PHRASES = {
    rf"\b{WOMENS}\s+{WOMENS_BAG}\b": "bag",
    rf"\b{WOMENS_BAG}\s+(?:(?:for|pre)\s+)?{WOMENS}\b": "bag",
    r"\b(?:running shoes|bezecke topanky)\b": "sneakers",
    r"\b(?:musical instruments?|hudobne nastroje|hudobny nastroj)\b": "instrument",
}
CLAUSE = re.compile(
    r"(?<![\w'’])(with|including|without|excluding|except|no|not|vratane|bez|okrem|so?)(?!\w)\s+"
)
OPTIONAL = re.compile(r"\b(?:prefer(?:ujem|ably)?|ideally|idealne|nice to have|najlepsie)\b")
TURN_BOUNDARY = re.compile(
    r"\b(?:but|however|ale|avsak)\b|[;\n]+|(?<!\be\.g)(?<!\bnapr)[.!?]\s+|"
    r",\s+(?=(?:(?:i want|i(?:'m| am) looking|find|show|hladam|najdi|chcem|"
    r"must|musi|under|up to|at most|budget|max(?:imum)?|najviac)\b|do\s+(?=[€\d])))"
)
NEGATIVE = {"without", "excluding", "except", "no", "not", "bez", "okrem"}
STRUCTURED_DETAIL = re.compile(
    r"\b(?:storage|gb|mp|megapixel\w*|ulozisk\w*|frame|ram\w*|shipping|delivery|"
    r"dorucen\w*|odber\w*|pickup|doprava|dopravou|\d+\s*(?:gb|mp)|"
    r"lower|minimum|budget|limit\w*|dolnej|cen(?:a|y|u|ou|ovy|oveho)|zmeny|dreven\w*|wooden|"
    r"kozen\w*|leather|latkov\w*|fabric)\b"
)
STRUCTURED_COLOR = re.compile(
    r"\s*(?:" + "|".join(COLORS.values()) + r")(?:\s+(?:colou?r|farbou))?[.!?\s]*"
)
NEGATION = re.compile(
    r"\b(?:no|not|without|missing|excluded|never|isn.t|doesn.t|bez|nie|chyba|chybaju|"
    r"neobsahuje|nezahrna|nepridavam|nedodavam|nefunkc\w*)\b"
)
INCIDENTAL = re.compile(
    r"\b(?:compatible with|works with|fits|case for|cover for|compared to|"
    r"supports|port for|for my|designed for|better than|"
    r"kompatibiln\w* s|pasuje na|puzdro na|obal na)\b"
)
ACCESSORY_TERMS = {"battery", "charger", "case", "lens", "lenses", "receiver", "cable", "dock"}
INCLUSION = re.compile(
    r"\b(?:includes?|included|including|comes with|with|provided|supplied|"
    r"obsahuje|pridavam|sucast\w*|vratane|so?)\b"
)
MODEL_SUFFIXES = {
    "pro",
    "max",
    "plus",
    "ultra",
    "mini",
    "lite",
    "air",
    "fe",
    "se",
    "xl",
    "slim",
    "digital",
}


def is_identifier(word):
    return any(ch.isdigit() for ch in word)


def stem(word):
    """A conservative prefix shared by Slovak and English inflections of the same word."""
    if is_identifier(word) or len(word) <= 4:
        return word
    return word[: max(4, len(word) - 2)]


def same_word(query, word):
    if query == word:
        return True
    if is_identifier(query) or is_identifier(word):
        return False
    shorter = min(len(query), len(word))
    if shorter < 3 or abs(len(query) - len(word)) > 3:
        return False
    prefix = 0
    for a, b in zip(query, word, strict=False):
        if a != b:
            break
        prefix += 1
    if prefix == 3:
        return max(len(query), len(word)) <= 5
    # Inflections differ only in the last two or three letters (konzola/konzolu,
    # stolička/stoličkou); different words that share a stem (stolík/stolička,
    # Steinway/Steiff) differ earlier.
    return prefix >= max(4, max(len(query), len(word)) - 2)


def _normalize_phrases(text):
    for pattern, term in PHRASES.items():
        text = re.sub(pattern, term, text)
    return text


def tokens(text):
    text = _normalize_phrases(folded(product_words(text)))
    return [ALIASES.get(word, word) for word in re.findall(r"[^\W_]+", text)]


def phrase_at(words, phrase):
    return next(
        (i for i in range(len(words) - len(phrase) + 1) if words[i : i + len(phrase)] == phrase),
        None,
    )


def lexical_fields(title, description, attributes):
    model = attributes.get("model", "")
    return {
        "lexical_title": " ".join(tokens(title)),
        "lexical_description": " ".join(tokens(description)),
        "lexical_model": " ".join(tokens(model)) if isinstance(model, str) else "",
    }


@dataclass(frozen=True)
class Detail:
    words: tuple[str, ...]
    required: bool
    positive: bool


@dataclass(frozen=True)
class SearchIntent:
    product: tuple[str, ...]
    details: tuple[Detail, ...]

    @classmethod
    def parse(cls, text):
        source = _normalize_phrases(folded(product_words(text)))
        details = []
        core = re.split(r"\b(?:includes?|contains?|obsahuje)\b", source, maxsplit=1)
        parts = CLAUSE.split(core[0])
        product, *parts = parts
        optional_start = OPTIONAL.search(product)
        if optional_start:
            optional = product[optional_start.end() :]
            product = product[: optional_start.start()]
            if words := detail_words(optional):
                details.append(Detail(words, False, True))
        optional_seen = bool(optional_start)
        for marker, content in zip(parts[::2], parts[1::2], strict=True):
            required = content
            option = ""
            if match := OPTIONAL.search(content):
                required = content[: match.start()]
                option = content[match.end() :]
            for value in re.split(r"\b(?:and|a)\b|,", required):
                if words := detail_words(value):
                    details.append(Detail(words, not optional_seen, marker not in NEGATIVE))
            if option:
                optional_seen = True
                if words := detail_words(option):
                    details.append(Detail(words, False, True))
            optional_seen |= bool(OPTIONAL.search(content))
        if len(core) == 2 and (words := detail_words(core[1])):
            details.append(Detail(words, True, True))
        return cls(tuple(tokens(OPTIONAL.split(product)[0])), tuple(details))

    def query(self):
        fragments = [" ".join(self.product)]
        for detail in sorted(self.details, key=lambda item: not item.required):
            marker = "with" if detail.positive else "without"
            if not detail.required:
                marker = "prefer " + marker
            fragments.append(marker + " " + " ".join(detail.words))
        return " ".join(fragment for fragment in fragments if fragment)


def extract_turn_parts(text):
    """Keep hard clauses after a preference and product requests after a detail."""
    required = []
    preferences = []
    for clause in TURN_BOUNDARY.split(text):
        if match := OPTIONAL.search(clause):
            preferences.extend(SearchIntent.parse(clause[match.start() :]).details)
            clause = clause[: match.start()]
        required.append(clause)
    return required, tuple(preferences)


def extract_details(text):
    """Keep structured filter wording available to the existing criteria interpreter."""
    text = re.sub(
        r"^\s*(?:(?:it\s+)?must\s+(?:include|have)|(?:musi|ma)\s+(?:mat|obsahovat))\b",
        "with",
        text,
    )
    text = re.sub(r"^\s*(?:(?:it\s+)?must\s+be|musi\s+byt)\b", "", text)
    parts = CLAUSE.split(text)
    product, *parts = parts
    kept = [product]
    consumed = []
    for marker, content in zip(parts[::2], parts[1::2], strict=True):
        for segment in re.split(r"\b(?:and|a)\b|,", content):
            if STRUCTURED_COLOR.fullmatch(segment) and marker not in NEGATIVE:
                kept.append(re.sub(r"\b(?:colou?r|farbou)\b", "", segment))
            elif STRUCTURED_DETAIL.search(segment) or (marker == "vratane" and not tokens(segment)):
                kept.extend((marker, segment))
            else:
                consumed.extend((marker, segment))
    return " ".join(kept), SearchIntent.parse(" ".join(consumed)).details


def detail_words(value):
    color = re.sub(r"\b(?:colou?r|farbou)\b", "", value).strip(" .!?")
    for name, pattern in COLORS.items():
        if re.fullmatch(pattern, color):
            return (name,)
    return tuple(
        word
        for word in tokens(value)
        if word not in {"a", "an", "the", "with", "s", "so", "included", "please", "prosim"}
    )


def evidence(row, detail):
    """Only assert a fact from a typed field or a matching, non-incidental clause."""
    positive = negative = False
    if len(detail.words) == 1 and detail.words[0] in COLORS and row.color:
        positive = row.color == detail.words[0]
        negative = not positive
    for value in (row.color, row.brand, row.condition):
        if tuple(tokens(value)) == detail.words:
            positive = True
    for name, value in row.verified_attributes.items():
        if isinstance(value, bool) and tuple(tokens(name)) == detail.words:
            positive |= value
            negative |= not value
        if isinstance(value, str) and tuple(tokens(value)) == detail.words:
            positive = True
    for clause in re.split(
        r"[.!?;\n]+|\b(?:but|ale)\b", folded(row.title + "\n" + row.description)
    ):
        if INCIDENTAL.search(clause):
            continue
        words = tokens(clause)
        if not all(any(same_word(term, word) for word in words) for term in detail.words):
            continue
        if NEGATION.search(clause):
            negative = True
        elif not (set(detail.words) & ACCESSORY_TERMS) or (
            INCLUSION.search(clause) or set(words) == set(detail.words)
        ):
            positive = True
    return (positive and not negative) if detail.positive else (negative and not positive)
