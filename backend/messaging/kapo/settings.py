"""Settings for the Messaging service and its owned database."""

import os

from kapo_support.service import service_settings

globals().update(service_settings("messaging", os.environ))
MESSAGING_GATEWAY_KEY = os.environ.get("MESSAGING_GATEWAY_KEY", "")
MESSAGING_COMMERCE_KEY = os.environ.get("MESSAGING_COMMERCE_KEY", "")
