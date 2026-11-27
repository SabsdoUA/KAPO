"""Store bounded, encrypted private evidence in the Identity database."""

from base64 import b64decode
from os import urandom
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.db import transaction
from kapo_support.http import ApiProblem

from .models import IdentityEvidence, User

MAX_BYTES = 2 * 1024 * 1024
MAX_PENDING = 10


def store(actor, data):
    if not 1 <= len(data) <= MAX_BYTES:
        raise ApiProblem(422, "INVALID_EVIDENCE", "Provide a document up to 2 MiB.")
    try:
        key = b64decode(getattr(settings, "IDENTITY_EVIDENCE_KEY", ""), validate=True)
        if len(key) != 32:
            raise ValueError
    except ValueError as error:
        raise ApiProblem(
            503, "EVIDENCE_UNAVAILABLE", "Evidence intake is temporarily unavailable."
        ) from error
    reference = uuid4()
    nonce = urandom(12)
    encrypted = b"\x01" + nonce + AESGCM(key).encrypt(nonce, data, actor.bytes + reference.bytes)
    with transaction.atomic():
        owner = User.objects.select_for_update().filter(pk=actor).exclude(status="closed").first()
        if owner is None:
            raise ApiProblem(403, "NOT_AUTHORIZED", "This account cannot submit evidence.")
        if (
            IdentityEvidence.objects.filter(owner=owner, verification__isnull=True).count()
            >= MAX_PENDING
        ):
            raise ApiProblem(409, "EVIDENCE_LIMIT", "Submit your pending evidence first.")
        IdentityEvidence.objects.create(pk=reference, owner=owner, content=encrypted)
    return reference
