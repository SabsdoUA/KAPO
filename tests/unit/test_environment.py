"""Configuration must fail closed before starting providers."""

import importlib.util
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "environment", ROOT / "scripts/dev/validate_environment.py"
)
assert spec and spec.loader
environment: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(environment)


def local_config() -> dict[str, str]:
    config: dict[str, str] = environment.read_environment(ROOT / ".env.example")
    for key, value in config.items():
        if value == "GENERATE":
            config[key] = (
                f"postgresql://owner:{'a' * 32}@postgres/owner_db"
                if key.endswith("_DATABASE_URL")
                else "a" * 32
            )
    return config


def test_local_fake_configuration_is_valid() -> None:
    assert environment.validate(local_config()) == []


def test_redis_setting_can_be_omitted() -> None:
    config = local_config()
    config.pop("REDIS_URL")
    assert environment.validate(config) == []


def test_example_secrets_are_rejected() -> None:
    assert environment.validate(environment.read_environment(ROOT / ".env.example"))


def test_smtp_encryption_modes_are_exclusive() -> None:
    config = local_config()
    config.update(SMTP_USE_TLS="true", SMTP_USE_SSL="true")
    assert environment.validate(config)


def test_live_email_requires_credentials_and_tls() -> None:
    config = local_config()
    config.update(LIVE_EMAIL_ENABLED="true")
    assert environment.validate(config)
    config.update(SMTP_USERNAME="sender@example.com", SMTP_PASSWORD="app-password")
    assert environment.validate(config) == []
    config.update(SMTP_USE_TLS="false")
    assert environment.validate(config)
    assert "app-password" not in str(environment.validate(config))


def test_live_startup_cannot_be_enabled_with_fabricated_evidence() -> None:
    config = local_config()
    config.update(PROVIDER_MODE="live", PAYMENT_POLICY_EVIDENCE_ID="approved")
    assert environment.validate(config)


def test_invalid_quota_and_unknown_key_are_rejected() -> None:
    config = local_config()
    config.update(GUEST_AI_SUCCESS_LIMIT="-1", TYPO="value")
    assert len(environment.validate(config)) >= 2


def test_validation_does_not_echo_secrets() -> None:
    config = local_config()
    config["SESSION_SECRET"] = "sensitive"
    assert "sensitive" not in str(environment.validate(config))
