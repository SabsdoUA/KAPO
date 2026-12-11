"""Settings for the Commerce service, its owned database and carrier access."""

import json
import os

from kapo_support.service import service_settings

globals().update(service_settings("commerce", os.environ))

COMMERCE_GATEWAY_KEY = os.environ.get("COMMERCE_GATEWAY_KEY", "")
MARKETPLACE_COMMERCE_KEY = os.environ.get("MARKETPLACE_COMMERCE_KEY", "")
MESSAGING_COMMERCE_KEY = os.environ.get("MESSAGING_COMMERCE_KEY", "")
COMMERCE_IDENTITY_KEY = os.environ.get("COMMERCE_IDENTITY_KEY", "")
COMMERCE_MARKETPLACE_HOST = os.environ.get("COMMERCE_MARKETPLACE_HOST", "marketplace")
COMMERCE_MESSAGING_HOST = os.environ.get("COMMERCE_MESSAGING_HOST", "messaging")
COMMERCE_IDENTITY_HOST = os.environ.get("COMMERCE_IDENTITY_HOST", "identity")

# Simulated carrier responses exist only in an explicitly labeled local or test profile.
COMMERCE_CARRIER_SIMULATION = os.environ.get("COMMERCE_CARRIER_SIMULATION") == "1"
if COMMERCE_CARRIER_SIMULATION and os.environ.get("APP_ENV") not in {"local", "test"}:
    raise RuntimeError("Simulated carriers are restricted to local and test profiles")

# The fake payment provider moves no money; it is the only provider until T075/T088.
COMMERCE_FAKE_PAYMENTS = os.environ.get("COMMERCE_FAKE_PAYMENTS") == "1"
if COMMERCE_FAKE_PAYMENTS and os.environ.get("APP_ENV") not in {"local", "test"}:
    raise RuntimeError("Fake payments are restricted to local and test profiles")

# KAPO's carrier price list: {"version", "label", "max_weight_g", "max_dims_cm", "services"},
# given as JSON or as the path of a JSON file. Empty: the bundled rate_card.json (or the
# test price list in the simulated profile). A service is offered only with a price.
_rate_card = os.environ.get("COMMERCE_RATE_CARD", "").strip()
if _rate_card and not _rate_card.startswith("{"):
    with open(_rate_card, encoding="utf8") as _file:
        _rate_card = _file.read()
COMMERCE_RATE_CARD = json.loads(_rate_card) if _rate_card else None

# Packeta: no sandbox exists; these settings create real packets when supplied.
PACKETA_API_KEY = os.environ.get("PACKETA_API_KEY", "")
PACKETA_API_PASSWORD = os.environ.get("PACKETA_API_PASSWORD", "")
PACKETA_ESHOP = os.environ.get("PACKETA_ESHOP", "")
PACKETA_SK_HOME_CARRIER_ID = os.environ.get("PACKETA_SK_HOME_CARRIER_ID", "")
PACKETA_API_URL = os.environ.get("PACKETA_API_URL", "https://www.zasilkovna.cz/api/rest")
PACKETA_POINTS_URL = os.environ.get("PACKETA_POINTS_URL", "https://pickup-point.api.packeta.com/v5")

# GLS Slovakia MyGLS: the documented test host is the default.
GLS_API_URL = os.environ.get("GLS_API_URL", "https://api.test.mygls.sk")
GLS_USERNAME = os.environ.get("GLS_USERNAME", "")
GLS_PASSWORD = os.environ.get("GLS_PASSWORD", "")
GLS_CLIENT_NUMBER = os.environ.get("GLS_CLIENT_NUMBER", "")
# "public" reads the unauthenticated GLS Slovakia ParcelShop and ParcelLocker map feed.
GLS_POINT_SOURCE = os.environ.get("GLS_POINT_SOURCE", "public")
GLS_POINTS_URL = os.environ.get(
    "GLS_POINTS_URL", "https://map.gls-slovakia.com/data/deliveryPoints/sk.json"
)
CARRIER_TIMEOUT_SECONDS = float(os.environ.get("COMMERCE_CARRIER_TIMEOUT", "12"))
