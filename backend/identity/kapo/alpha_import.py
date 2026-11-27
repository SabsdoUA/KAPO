"""Explicit reconciliation of verified Alpha Google identities."""

import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from PIL import Image

from .google import GOOGLE_ISSUER
from .models import AlphaAccountLink, ExternalIdentity, PrivateProfile, User, normalized_email
from .profiles import LIMITS, MAX_IMAGE


def _read_profiles(database):
    fields = (*LIMITS, "avatar", "revision")
    if not database.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='profile'"
    ).fetchone():
        return {}
    return {
        row[0]: dict(zip(fields, row[1:], strict=True))
        for row in database.execute("SELECT account_id," + ",".join(fields) + " FROM profile")
    }


def _import_profile(user, values):
    profile = PrivateProfile.objects.filter(user=user).first()
    if profile is not None:
        if any(getattr(profile, key) != value for key, value in values.items()):
            raise ValueError("Destination profile differs from the archived Alpha profile")
        return
    avatar = values["avatar"]
    if avatar is not None:
        try:
            if not 0 < len(avatar) <= MAX_IMAGE:
                raise ValueError
            with Image.open(BytesIO(avatar), formats=("JPEG",)) as image:
                if max(image.size) > 384 or image.getexif():
                    raise ValueError
                image.verify()
        except (OSError, ValueError, Image.DecompressionBombError):
            raise ValueError("Unexpected image in the archived Alpha profile") from None
    imported = PrivateProfile(user=user, **values)
    try:
        imported.full_clean(exclude={"avatar"})
    except ValidationError:
        raise ValueError("Invalid or conflicting archived Alpha profile") from None
    imported.save()


def import_verified_accounts(source: Path) -> int:
    """Read the local source without modifying it or copying session credentials.

    A matching email without the corresponding provider identity is a conflict
    requiring the existing account's authenticated linking process.
    """
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as database:
        rows = database.execute(
            "SELECT account.id, account.email, identity.issuer, identity.subject "
            "FROM account JOIN identity ON identity.account_id = account.id ORDER BY account.id"
        ).fetchall()
        profiles = _read_profiles(database)
    inserted = 0
    with transaction.atomic():
        for local_id, email, issuer, subject in rows:
            if issuer not in (GOOGLE_ISSUER, "accounts.google.com") or not subject:
                continue
            link = ExternalIdentity.objects.filter(issuer=GOOGLE_ISSUER, subject=subject).first()
            if link:
                user = User.objects.select_for_update().get(pk=link.user_id)
            else:
                address = normalized_email(email)
                if User.objects.filter(email=address).exists():
                    raise ValueError("Alpha account requires verified ownership linking")
                user = User.objects.create(email=address, email_verified_at=timezone.now())
                ExternalIdentity.objects.create(user=user, issuer=GOOGLE_ISSUER, subject=subject)
            mapping, created = AlphaAccountLink.objects.get_or_create(
                local_account_id=local_id, defaults={"user": user}
            )
            if mapping.user_id != user.pk:
                raise ValueError("Conflicting Alpha identity mapping")
            if local_id in profiles:
                _import_profile(user, profiles[local_id])
            inserted += int(created)
    return inserted
