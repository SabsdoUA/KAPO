"""Pickup point and parcel locker search by city or postal code.

Sources: the Packeta v5 pickup point feeds (branch and Z-BOX, API key required), the
public GLS Slovakia ParcelShop/ParcelLocker map feed, or labeled test points in the
simulated profile. The server resolves the chosen point again on submission, so the
stored name and address come from the carrier source, not from the browser.
"""

import json
import threading
import time
import unicodedata
import urllib.error
import urllib.request

from django.conf import settings

CACHE_SECONDS = 6 * 3600
_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


class PointsUnavailable(Exception):
    pass


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return text.lower().replace(" ", "")


TEST_PACKETA = [
    (
        "9100101",
        "Bratislava, Obchodná 12 (TEST)",
        "Obchodná 12",
        "Bratislava",
        "811 06",
        "pickup_point",
    ),
    (
        "9100102",
        "Bratislava, Eurovea Z-BOX (TEST)",
        "Pribinova 8",
        "Bratislava",
        "811 09",
        "locker",
    ),
    (
        "9100103",
        "Bratislava-Petržalka, Aupark (TEST)",
        "Einsteinova 18",
        "Bratislava",
        "851 01",
        "pickup_point",
    ),
    ("9100104", "Košice, Hlavná 40 (TEST)", "Hlavná 40", "Košice", "040 01", "pickup_point"),
    ("9100105", "Košice, Optima Z-BOX (TEST)", "Moldavská cesta 32", "Košice", "040 11", "locker"),
    ("9100106", "Žilina, Národná 5 (TEST)", "Národná 5", "Žilina", "010 01", "pickup_point"),
    (
        "9100107",
        "Žilina, Mirage Z-BOX (TEST)",
        "Námestie A. Hlinku 7",
        "Žilina",
        "010 01",
        "locker",
    ),
    (
        "9100108",
        "Nitra, Štefánikova 30 (TEST)",
        "Štefánikova trieda 30",
        "Nitra",
        "949 01",
        "pickup_point",
    ),
    (
        "9100109",
        "Banská Bystrica, Europa SC (TEST)",
        "Na Troskách 25",
        "Banská Bystrica",
        "974 01",
        "pickup_point",
    ),
    ("9100110", "Prešov, Max Z-BOX (TEST)", "Vihorlatská 1", "Prešov", "080 01", "locker"),
    ("9100111", "Trnava, Hlavná 17 (TEST)", "Hlavná 17", "Trnava", "917 01", "pickup_point"),
    (
        "9100112",
        "Trenčín, Mierové námestie 2 (TEST)",
        "Mierové námestie 2",
        "Trenčín",
        "911 01",
        "pickup_point",
    ),
]
TEST_GLS = [
    (
        "SIM-GLS-81101",
        "GLS ParcelShop Bratislava Staré Mesto (TEST)",
        "Laurinská 3",
        "Bratislava",
        "811 01",
        "pickup_point",
    ),
    (
        "SIM-GLS-81102",
        "GLS ParcelLocker Bratislava Nivy (TEST)",
        "Mlynské nivy 5",
        "Bratislava",
        "821 09",
        "locker",
    ),
    (
        "SIM-GLS-04001",
        "GLS ParcelShop Košice centrum (TEST)",
        "Mlynská 9",
        "Košice",
        "040 01",
        "pickup_point",
    ),
    (
        "SIM-GLS-04002",
        "GLS ParcelLocker Košice Aupark (TEST)",
        "Námestie osloboditeľov 1",
        "Košice",
        "040 01",
        "locker",
    ),
    (
        "SIM-GLS-01001",
        "GLS ParcelShop Žilina (TEST)",
        "Hurbanova 20",
        "Žilina",
        "010 01",
        "pickup_point",
    ),
    ("SIM-GLS-94901", "GLS ParcelLocker Nitra (TEST)", "Akademická 1", "Nitra", "949 01", "locker"),
]


def _fixtures(rows) -> list[dict]:
    return [
        {"id": i, "name": n, "street": s, "city": c, "zip": z, "kind": k, "test": True}
        for i, n, s, c, z, k in rows
    ]


def _download(url: str, limit: int = 40 * 1024 * 1024):
    # The GLS map refuses the default urllib agent.
    headers = {"Accept": "application/json", "User-Agent": "KAPO-marketplace/1.0"}
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return json.loads(reply.read(limit))
    except (OSError, urllib.error.URLError, ValueError, TimeoutError) as error:
        raise PointsUnavailable(type(error).__name__) from None


def _packeta() -> list[dict]:
    base = settings.PACKETA_POINTS_URL.rstrip("/")
    key = settings.PACKETA_API_KEY
    rows = []
    for feed, kind in (("branch", "pickup_point"), ("box", "locker")):
        data = _download(f"{base}/{key}/{feed}/json?lang=sk&country=sk")
        items = data.get("data", data) if isinstance(data, dict) else data
        for row in items if isinstance(items, list) else []:
            if not isinstance(row, dict) or str(row.get("country", "sk")).lower() != "sk":
                continue
            status = row.get("status")
            if isinstance(status, dict) and str(status.get("statusId", "1")) != "1":
                continue
            rows.append(
                {
                    "id": str(row.get("id", "")),
                    "name": str(row.get("name") or row.get("place") or ""),
                    "street": str(row.get("street", "")),
                    "city": str(row.get("city", "")),
                    "zip": str(row.get("zip", "")),
                    "kind": "locker" if kind == "locker" or row.get("type") == "zbox" else kind,
                    "test": False,
                }
            )
    return rows


def _gls_public() -> list[dict]:
    data = _download(settings.GLS_POINTS_URL)
    rows = []
    for row in data.get("items", []) if isinstance(data, dict) else []:
        if not isinstance(row, dict):
            continue
        contact = row.get("contact") or {}
        features = row.get("features")
        if isinstance(features, list) and features and "pickup" not in features:
            continue
        rows.append(
            {
                "id": str(row.get("id", "")),
                "name": str(row.get("name", "")),
                "street": str(contact.get("address", "")),
                "city": str(contact.get("city", "")),
                "zip": str(contact.get("postalCode", "")),
                "kind": "locker" if row.get("type") == "parcel-locker" else "pickup_point",
                "test": False,
            }
        )
    return rows


def source(carrier: str) -> str:
    if carrier == "gls" and settings.GLS_POINT_SOURCE == "public":
        return "gls-public"
    if settings.COMMERCE_CARRIER_SIMULATION:
        return f"{carrier}-test"
    if carrier == "packeta" and settings.PACKETA_API_KEY:
        return "packeta-feed"
    return ""


def all_points(carrier: str) -> list[dict]:
    name = source(carrier)
    loaders = {
        "packeta-test": lambda: _fixtures(TEST_PACKETA),
        "gls-test": lambda: _fixtures(TEST_GLS),
        "packeta-feed": _packeta,
        "gls-public": _gls_public,
    }
    if name not in loaders:
        raise PointsUnavailable("not configured")
    with _lock:
        cached = _cache.get(name)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
    rows = [row for row in loaders[name]() if row["id"] and row["name"]]
    with _lock:
        _cache[name] = (time.monotonic(), rows)
    return rows


def search(carrier: str, kind: str, query: str, limit: int = 20) -> list[dict]:
    term = _fold(query)
    if len(term) < 2:
        return []
    matches = []
    for row in all_points(carrier):
        if row["kind"] != kind:
            continue
        zip_code = _fold(row["zip"])
        city = _fold(row["city"])
        if (term.isdigit() and zip_code.startswith(term)) or (
            not term.isdigit() and (city.startswith(term) or term in _fold(row["name"]))
        ):
            matches.append(row)
    matches.sort(key=lambda row: (not _fold(row["city"]).startswith(term), row["zip"], row["name"]))
    return matches[:limit]


def resolve(carrier: str, kind: str, point_id: str) -> dict | None:
    for row in all_points(carrier):
        if row["id"] == point_id and row["kind"] == kind:
            return row
    return None


def address(row: dict) -> str:
    return ", ".join(
        part for part in (row["street"], f"{row['zip']} {row['city']}".strip()) if part
    )
