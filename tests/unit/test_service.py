import pytest
from kapo_support.service import service_settings


def environment():
    return {
        "APP_ENV": "local",
        "IDENTITY_DATABASE_URL": "postgresql://identity:secret@postgres/identity_db",
        "IDENTITY_SERVICE_SECRET": "x" * 64,
    }


def test_service_has_one_owned_database():
    settings = service_settings("identity", environment())
    assert set(settings["DATABASES"]) == {"default"}
    assert settings["DATABASES"]["default"]["NAME"] == "identity_db"
    assert settings["DATABASES"]["default"]["USER"] == "identity"
    assert settings["DATABASES"]["default"]["CONN_MAX_AGE"] == 0
    assert settings["DEBUG"] is False


def test_other_owner_or_missing_secret_is_rejected():
    env = environment()
    env["IDENTITY_DATABASE_URL"] = "postgresql://commerce:secret@postgres/commerce_db"
    with pytest.raises(ValueError):
        service_settings("identity", env)
    env = environment()
    del env["IDENTITY_SERVICE_SECRET"]
    with pytest.raises(ValueError):
        service_settings("identity", env)


def test_production_requires_separate_release_gate():
    env = environment()
    env["APP_ENV"] = "production"
    with pytest.raises(ValueError):
        service_settings("identity", env)
