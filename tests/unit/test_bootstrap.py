"""Local infrastructure provisioning accepts only service-owned targets."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_module():
    spec = importlib.util.spec_from_file_location(
        "bootstrap_resources", ROOT / "scripts/dev/bootstrap_resources.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_owner_url_is_validated_before_connecting():
    module = load_module()
    assert (
        module.owner_connection("identity", "postgresql://identity:abc@postgres/identity_db")[
            "dbname"
        ]
        == "identity_db"
    )
    for url in (
        "postgresql://identity:abc@production/identity_db",
        "postgresql://commerce:abc@postgres/identity_db",
        "postgresql://identity:abc@postgres/commerce_db",
        "postgresql://identity:abc@postgres/identity_db?options=unsafe",
    ):
        with pytest.raises(ValueError):
            module.owner_connection("identity", url)


def test_all_seven_owners_are_explicit():
    assert set(load_module().OWNERS) == {
        "identity",
        "marketplace",
        "ai_search",
        "messaging",
        "commerce",
        "moderation",
        "notifications",
    }
