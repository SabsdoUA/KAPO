"""Create explicit local test roles with generated credentials and no external mail."""

import json
import os
from secrets import token_urlsafe
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from ...models import PrivacyPreferences, Restriction, StaffGrant, User

ROLES = {
    "buyer": (),
    "seller-one": (),
    "seller-two": (),
    "moderator": ("ops.moderation.*", "ops.users.restrict"),
    "dispute-reviewer": ("ops.disputes.*",),
    "restricted": (),
}


class Command(BaseCommand):
    help = "Provision synthetic accounts. Capture the generated credentials in a private file."

    def handle(self, *args, **options):
        target = settings.DATABASES["default"]
        if (
            os.environ.get("APP_ENV") not in {"local", "test"}
            or os.environ.get("PROVIDER_MODE") != "fake"
            or target.get("HOST") != "postgres"
            or target.get("NAME") != "identity_db"
            or target.get("USER") != "identity"
        ):
            raise CommandError("Identity seeds require the local Identity owner database.")
        credentials = []
        users = {}
        with transaction.atomic():
            for role, scopes in ROLES.items():
                identity = uuid5(NAMESPACE_URL, f"https://kapo.invalid/fixtures/identity/{role}")
                email = f"{role}@kapo.invalid"
                user = User.objects.filter(pk=identity).first()
                if user is None:
                    if User.objects.filter(email=email).exists():
                        raise CommandError(
                            "A synthetic address is already owned by another account."
                        )
                    password = token_urlsafe(24)
                    user = User.objects.create(
                        pk=identity,
                        email=email,
                        password_hash=make_password(password),
                        email_verified_at=timezone.now(),
                    )
                    credentials.append({"role": role, "email": email, "password": password})
                users[role] = user
                PrivacyPreferences.objects.get_or_create(user=user)
                for scope in scopes:
                    StaffGrant.objects.get_or_create(user=user, action_scope=scope)
            Restriction.objects.get_or_create(
                user=users["restricted"],
                staff_actor=users["moderator"],
                action_scope="listings.publish",
                defaults={"reason": "Synthetic test restriction"},
            )
        self.stdout.write(json.dumps(credentials))
