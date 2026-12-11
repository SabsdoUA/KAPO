"""Small offline vocabulary for common searches when local inference is unavailable."""

import re
import unicodedata

# These are product terms, usable in both titles and queries. Keep brand and model
# strings outside this vocabulary.
PRODUCTS = {
    "car": (
        "auto",
        "autá",
        "auta",
        "automobil",
        "automobily",
        "osobné vozidlo",
        "cars",
        "voiture",
        "voitures",
        "samochód",
        "samochodu",
        "coche",
        "авто",
        "автомобіль",
        "автомобиль",
    ),
    "drums": (
        "drum kit",
        "drum kits",
        "drum set",
        "drum sets",
        "bicie nástroje",
        "bicie",
        "bicích",
        "bicich",
        "bicí",
        "bici",
        "bubny",
        "bubnoch",
        "барабани",
        "барабани́",
        "барабанах",
        "барабаны",
        "ударна установка",
        "schlagzeug",
        "batería acústica",
        "dobfelszerelés",
    ),
    "cosmetics": (
        "kozmetika",
        "kozmetiky",
        "kozmetiku",
        "make-up",
        "makeup",
        "косметика",
        "косметики",
    ),
    "lipstick": ("rúž", "rúžu", "rúže", "помада", "помаду", "lipsticks"),
    "eyeliner": (
        "očná ceruzka",
        "očnú ceruzku",
        "eye pencil",
        "eye pencils",
        "eyeliners",
        "олівець для очей",
        "карандаш для глаз",
    ),
    "lipliner": ("ceruzka na pery", "lip liner", "олівець для губ", "карандаш для губ"),
    "mascara": ("riasenka", "riasenku", "туш для вій", "тушь для ресниц"),
    "eyeshadow": ("očné tiene", "eye shadow", "тіні для повік", "тени для век"),
    "bag": (
        "dámska kabelka",
        "dámsku kabelku",
        "dámske kabelky",
        "kabelka",
        "kabelku",
        "kabelky",
        "handtasche",
        "sac à main",
        "sac a main",
        "bolso",
        "bolsa de mano",
        "borsetta",
        "borsa da donna",
        "torebka",
        "torebkę",
        "damska torebka",
        "damską torebkę",
        "kézitáska",
        "kézitáskát",
        "сумка",
        "сумку",
        "жіноча сумка",
        "жіночу сумку",
        "женская сумка",
        "женскую сумку",
        "geanta de mana",
        "geantă de mână",
        "ハンドバッグ",
        "手提包",
        "女包",
        "女士手提包",
        "حقيبة يد",
        "حقيبة نسائية",
        "핸드백",
    ),
    "bicycle": (
        "fahrrad",
        "vélo",
        "velo",
        "bicicleta",
        "bicicletta",
        "rower",
        "roweru",
        "kerékpár",
        "kerékpárt",
        "велосипед",
        "fiets",
        "自転車",
        "自行车",
        "自行車",
        "دراجة",
        "자전거",
    ),
    "headphones": (
        "kopfhörer",
        "kopfhorer",
        "auriculares",
        "écouteurs",
        "ecouteurs",
        "cuffie",
        "słuchawki",
        "навушники",
        "наушники",
        "fejhallgató",
        "ヘッドホン",
        "耳机",
        "耳機",
        "سماعات",
        "헤드폰",
    ),
}
PRODUCT_GROUPS = {
    "cosmetics": frozenset(
        {"cosmetics", "lipstick", "eyeliner", "lipliner", "mascara", "eyeshadow"}
    ),
}

_PRODUCT_PATTERNS = [
    (
        re.compile(re.escape(literal)),
        canonical,
    )
    for canonical, words in PRODUCTS.items()
    for literal in sorted(words, key=len, reverse=True)
    if any("\u3000" <= char <= "\ud7ff" for char in literal)
]


def _plain(word):
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", word.casefold()) if not unicodedata.combining(ch)
    )


# Slovak buyers often type without diacritics ("ruz" for "r\u00fa\u017e"). A Latin word also matches
# its plain spelling, except where that spelling is another word ("ruze" is "ru\u017ee", roses).
_PLAIN_COLLISIONS = frozenset({"ruze", "ruzu"})


def _spellings(words):
    plain = {
        _plain(word)
        for word in words
        if re.fullmatch(r"[a-z ]+", _plain(word)) and _plain(word) not in _PLAIN_COLLISIONS
    }
    return {*words, *plain}


_SPACED_PRODUCTS = {
    canonical: re.compile(
        r"(?<!\w)(?:"
        + "|".join(
            re.escape(word)
            for word in sorted(_spellings(words), key=len, reverse=True)
            if not any("\u3000" <= ch <= "\ud7ff" for ch in word)
        )
        + r")(?!\w)",
        re.IGNORECASE,
    )
    for canonical, words in PRODUCTS.items()
}
_LOOKUP = re.compile(
    r"^\s*(?:(?:ich (?:suche|möchte(?: kaufen)?)|je cherche|je veux acheter|"
    r"busco|(?:yo\s+)?quiero comprar|cerco|voglio comprare|szukam|chcę kupić|"
    r"keresek|szeretnék venni|(?:я\s+)?(?:шукаю|хочу купити|ищу|хочу купить)|"
    r"ik zoek|caut|أبحث عن|اريد شراء|أريد شراء|"
    r"探しています|我想买|我想買|我想要|寻找|尋找)\s*"
    r"(?:(?:eine[nm]?|ein|un[e]?|una)\s+|(?:一个|一個)\s*)?)",
    re.IGNORECASE,
)
_AFTER_PRODUCT = re.compile(
    r"\s*(?:を(?:探しています|探している|探す|買いたい)|が欲しい|"
    r"을 찾고 있어요|를 사고 싶어요)[。.!！]?\s*$"
)
_PRICE = (
    (
        r"\b(?:menos de|moins de|unter|sotto|poniżej|менше ніж|дешевше ніж|أقل من)\s*(?=[€\d])",
        "under ",
    ),
    (r"\b(?:hasta|jusqu['’]à|bis zu|fino a|legfeljebb|до|حتى)\s*(?=[€\d])", "up to "),
    (r"(?P<amount>[€\d][\d.,\s€]*(?:EUR|euros?)?)\s*(?:以下|以内|以内で)", r" up to \g<amount> "),
)
_CONDITION = (
    (
        r"\b(?:d['’]occasion|gebraucht(?:e[snmr]?)?|usad[oa]s?|usat[oaie]|używan[eyąa]|használt|вживан[а-яіїє]+|б/у|مستعمل[ة]?)\b|中古|二手",
        " used ",
    ),
    (
        r"\b(?:neuf|neuve|neue[nrs]?|nuevo|nueva|nuovo|nuova|now[eyaą]|új|нов[а-яіїє]+|جديد[ة]?)\b|新品|全新",
        " new ",
    ),
)


def product_words(text):
    """Canonical product vocabulary shared by index ingestion and retrieval."""
    for canonical, pattern in _SPACED_PRODUCTS.items():
        text = pattern.sub(canonical, text)
    for pattern, canonical in _PRODUCT_PATTERNS:
        text = pattern.sub(f" {canonical} ", text)
    return text


def offline_query(text):
    """Translate recognized product requests using local rules only."""
    normalized = unicodedata.normalize("NFKC", text)
    # Price and condition words are translated even when no product word is known
    # ("шукаю айфон ..., вживаний" must still filter used items).
    products = product_words(normalized)
    products = _AFTER_PRODUCT.sub("", _LOOKUP.sub("", products))
    products = re.sub(r"欧元|歐元|ユーロ|يورو", " EUR ", products)
    for pattern, replacement in (*_PRICE, *_CONDITION):
        products = re.sub(pattern, replacement, products, flags=re.IGNORECASE)
    return products
