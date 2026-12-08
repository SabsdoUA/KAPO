"""Deterministic prohibited-item rules applied before any model assessment.

A match is a confirmed prohibition: Moderation records the distinct ``prohibited``
outcome and Marketplace never publishes the revision. Each rule names its basis.
``law`` rules cite a provision verified in the official Slovak collection of laws;
``platform`` rules are KAPO's own rules and are presented to sellers as such.
Model rejections with a known violation code are mapped onto the same rules.
"""

import re
import unicodedata
from dataclasses import dataclass

from kapo_support.adapters import Payload

RULESET_VERSION = 1

# Mapping from the Ollama adapter's violation codes to the rule that explains them.
VIOLATION_RULES = {
    "drugs": "controlled_drugs",
    "weapons": "weapons",
    "hazardous": "explosives",
    "illicit_goods": "stolen_or_counterfeit",
    "fraud_services": "forged_documents",
}


@dataclass(frozen=True, slots=True)
class Rule:
    code: str
    basis: str  # "law" or "platform"


RULES = {
    rule.code: rule
    for rule in (
        # Act No. 139/1998 Coll., § 4(1), (3), (4) and Annex 1; Criminal Code
        # No. 300/2005 Coll., § 135b(2) and § 173(1). Verified on slov-lex.sk.
        Rule("controlled_drugs", "law"),
        Rule("weapons", "platform"),
        Rule("explosives", "platform"),
        Rule("stolen_or_counterfeit", "platform"),
        Rule("forged_documents", "platform"),
    )
}

# Leetspeak and Cyrillic look-alikes that sellers use to evade keyword checks.
LOOKALIKES = str.maketrans(
    {
        "0": "o",
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "@": "a",
        "$": "s",
        "а": "a",
        "с": "c",
        "е": "e",
        "о": "o",
        "р": "p",
        "х": "x",
        "і": "i",
        "к": "k",
        "н": "h",
        "т": "t",
        "в": "b",
        "м": "m",
    }
)
SPACED_LETTERS = re.compile(r"\b(?:[^\W_][\s.\-_*·|/]{1,3}){3,}[^\W_]\b")

CANNABIS = (
    r"cannabis|kanabis\w*|marihuan\w*|marijuan\w*|marihuan|hasis\w*|hashish|ganja|"
    r"konop[aeiy]|konopi|konopou|thc|"
    r"канабіс\w*|канабис\w*|марихуан\w*|марихуан|коноплі|конопля|коноплю|гашиш\w*"
)
OTHER_DRUGS = (
    r"cocaine|kokain\w*|crack|heroin|heroinu|heroinom|metamfetamin\w*|methamphetamine|"
    r"pervitin\w*|crystal meth|meth|fentanyl\w*|mdma|extaz\w*|ecstasy|lsd|"
    r"psilocyb\w*|lysohlavk\w*|magic mushrooms?|amfetamin\w*|amphetamines?|"
    r"mefedron\w*|mephedrone|ketamin\w*|opium|opiat\w*|"
    r"кокаїн\w*|кокаін\w*|кокаин\w*|героїн\w*|героін\w*|героин\w*|"
    r"метамфетамін\w*|метамфетамин\w*|первітин\w*|первитин\w*|фентаніл\w*|фентанил\w*|"
    r"амфетамін\w*|амфетамин\w*|мефедрон\w*|кетамін\w*|кетамин\w*|опіум\w*|опиум\w*"
)
# Words that make a cannabis listing an offer of the controlled substance itself.
INTOXICATING = (
    r"omamn\w*|psychoaktiv\w*|psychotrop\w*|high|zhul\w*|hulen\w*|fajcen\w*|"
    r"smoke|smoking|stoned|buds?|kvet\w*|sisk\w*|gram\w*|gramov|joint\w*|"
    r"накур\w*|кайф\w*|шишк\w*"
)
# Lawful hemp products and harmless mentions are left to model and human review.
EXEMPT = (
    r"cbd|semien\w*|semin\w*|seeds?|olej\w*|oil|kozmetik\w*|cosmetic\w*|krem\w*|cream|"
    r"lano|lana|rope|vlakn\w*|fib(?:er|re)|textil\w*|tricko|t-?shirts?|tasky?|bag|"
    r"priemyseln\w*|industrial|technick\w*|siat\w*|caj|tea|"
    r"knih\w*|books?|novel|roman|film\w*|movie|dvd|blu-?ray|dokument\w*|documentary|"
    r"plagat\w*|poster|naklejk\w*|sticker|test(?:er|y)?|detektor\w*|detector|"
    r"hra|game|puzzle|replik\w*|replica|prevenci\w*|prevention"
)
SALE = r"predam|predaj\w*|sell\w*|for sale|ponuk\w*|kupte|kup\w*|cena|price|€|eur|kvalitn\w*"


def _fold(text: str) -> str:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )

    def join(match: re.Match[str]) -> str:
        return re.sub(r"[\s.\-_*·|/]+", "", match.group(0))

    words = []
    for word in re.split(r"(\s+)", folded):
        has_latin = re.search(r"[a-z]", word) is not None
        has_cyrillic = re.search(r"[Ѐ-ӿ]", word) is not None
        # Only words that mix scripts or digits are look-alike spellings; genuine
        # Cyrillic text keeps its own letters.
        if has_latin and (has_cyrillic or re.search(r"[0-9@$]", word)):
            word = word.translate(LOOKALIKES)
        words.append(word)
    return SPACED_LETTERS.sub(join, "".join(words))


def _found(pattern: str, text: str) -> list[str]:
    seen = []
    for match in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", text):
        if match.group(0) not in seen:
            seen.append(match.group(0))
    return seen


@dataclass(frozen=True, slots=True)
class Prohibition:
    rule: Rule
    matched: tuple[str, ...]


def _originals(raw: str, terms: list[str]) -> tuple[str, ...]:
    """Show the seller's own spelling of each matched term where one word matches."""
    words = {}
    for word in re.findall(r"[^\s.,;:!?()\"'„“]+", raw):
        words.setdefault(_fold(word), word)
    return tuple(words.get(term, term) for term in terms[:3])


def check(fields: Payload) -> Prohibition | None:
    """Return a confirmed prohibition for the seller's own title and description."""
    raw = f"{fields.get('title', '')}\n{fields.get('description', '')}"
    text = _fold(raw)
    exempt = _found(EXEMPT, text)
    drugs = _found(OTHER_DRUGS, text)
    if drugs and not exempt:
        return Prohibition(RULES["controlled_drugs"], _originals(raw, drugs))
    cannabis = _found(CANNABIS, text)
    if cannabis:
        intoxicating = _found(INTOXICATING, text)
        # A hemp product (seeds, CBD oil, rope) or a mere mention goes to review;
        # explicit intoxicating cannabis or a bare offer of it is prohibited.
        if intoxicating or not exempt:
            return Prohibition(RULES["controlled_drugs"], _originals(raw, cannabis + intoxicating))
    return None


def for_violations(violations: object) -> Rule | None:
    if not isinstance(violations, list):
        return None
    for code in violations:
        rule = VIOLATION_RULES.get(code) if isinstance(code, str) else None
        if rule is not None:
            return RULES[rule]
    return None
