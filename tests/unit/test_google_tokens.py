"""Verify real RSA signatures and fail closed on malformed provider claims."""

import base64
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa


@pytest.fixture(scope="module")
def google():
    path = Path(__file__).resolve().parents[2] / "backend/identity/kapo/google.py"
    spec = importlib.util.spec_from_file_location("kapo_google_token_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def encoded(value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def provider_token(key, claims, header=None):
    signed = encoded(header if header is not None else {"alg": "RS256", "kid": "fixture"})
    signed += "." + encoded(claims)
    signature = key.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256())
    return signed + "." + encoded(signature)


def keys(key):
    public = key.public_key().public_numbers()
    return [
        {
            "kid": "fixture",
            "kty": "RSA",
            "n": encoded(public.n.to_bytes(256, "big")),
            "e": encoded(public.e.to_bytes(3, "big")),
        }
    ]


def claims():
    now = int(time.time())
    return {
        "iss": "https://accounts.google.com",
        "aud": "fixture-client",
        "iat": now,
        "exp": now + 300,
        "nonce": "fixture-nonce",
        "sub": "provider-subject",
        "email_verified": True,
        "email": "Person@kapo.invalid",
    }


def test_google_checks_rsa_signature_and_claims(google, signing_key, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "fixture-client")
    token = provider_token(signing_key, claims())
    subject, address, _ = google.validate(token, "fixture-nonce", keys(signing_key))
    assert (subject, address) == ("provider-subject", "person@kapo.invalid")
    for invalid in (
        claims() | {"nonce": "other"},
        claims() | {"aud": "other-client"},
        claims() | {"email_verified": False},
        claims() | {"exp": 1},
        claims() | {"iat": True},
        claims() | {"nbf": "tomorrow"},
        claims() | {"email": "invalid@"},
        [],
    ):
        with pytest.raises(ValueError):
            google.validate(
                provider_token(signing_key, invalid), "fixture-nonce", keys(signing_key)
            )
    with pytest.raises(ValueError):
        google.validate(
            provider_token(signing_key, claims(), []), "fixture-nonce", keys(signing_key)
        )
    with pytest.raises(ValueError):
        google.validate(token, "fixture-nonce", [{"kid": "wrong"}])
    with pytest.raises(ValueError):
        google.validate(
            token,
            "fixture-nonce",
            keys(
                rsa.generate_private_key(
                    public_exponent=65537,
                    key_size=2048,
                )
            ),
        )
