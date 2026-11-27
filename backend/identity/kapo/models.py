from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator, validate_email
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class Status(models.TextChoices):
    ACTIVE = "active", "Active"
    RESTRICTED = "restricted", "Restricted"
    CLOSED = "closed", "Closed"


class Language(models.TextChoices):
    SK = "sk", "Slovak"
    EN = "en", "English"


class Purpose(models.TextChoices):
    VERIFY_EMAIL = "verify_email", "Verify email"
    RECOVERY = "recovery", "Recovery"


def normalized_email(email: str) -> str:
    address = email.strip().casefold()
    validate_email(address)
    if len(address) > 254:
        raise ValidationError("Email address is too long")
    return address


class User(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    email = models.EmailField(max_length=254)
    password_hash = models.CharField(max_length=256, null=True, blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.SK)
    created_at = models.DateTimeField(default=timezone.now)
    restriction_version = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="identity_unique_normalized_email"),
            models.CheckConstraint(
                condition=models.Q(status__in=Status.values), name="identity_valid_status"
            ),
            models.CheckConstraint(
                condition=models.Q(language__in=Language.values), name="identity_valid_language"
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = normalized_email(self.email)
        return super().save(*args, **kwargs)


class PrivateProfile(models.Model):
    user = models.OneToOneField(User, primary_key=True, on_delete=models.CASCADE)
    username = models.CharField(max_length=30, blank=True)
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    country = models.CharField(max_length=80, blank=True)
    city = models.CharField(max_length=100, blank=True)
    shipping_address = models.CharField(max_length=250, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    avatar = models.BinaryField(null=True)
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("username"),
                condition=~models.Q(username=""),
                name="identity_private_profile_unique_username",
            ),
        ]


class ExternalIdentity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    issuer = models.CharField(max_length=255)
    subject = models.CharField(max_length=255)
    linked_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["issuer", "subject"], name="identity_provider_subject")
        ]


def digest_field():
    return models.CharField(
        max_length=64, unique=True, validators=[RegexValidator(r"\A[0-9a-f]{64}\Z")]
    )


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    token_hash = digest_field()
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_auth_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("created_at")),
                name="identity_session_positive_lifetime",
            ),
        ]


class VerificationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    purpose = models.CharField(max_length=16, choices=Purpose.choices)
    token_hash = digest_field()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(purpose__in=Purpose.values), name="identity_challenge_purpose"
            ),
        ]


class AlphaAccountLink(models.Model):
    """Identity-owned mapping from native Alpha numbers to durable UUIDs."""

    local_account_id = models.PositiveBigIntegerField(primary_key=True)
    user = models.OneToOneField(User, on_delete=models.PROTECT)


class Theme(models.TextChoices):
    DARK = "dark", "Dark"
    LIGHT = "light", "Light"


class PrivacyPreferences(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True)
    personalization_enabled = models.BooleanField(default=False)
    conversation_opt_in = models.BooleanField(default=False)
    consent_version = models.PositiveBigIntegerField(default=0)
    version = models.PositiveBigIntegerField(default=0)
    theme = models.CharField(max_length=5, choices=Theme.choices, default=Theme.DARK)
    updated_at = models.DateTimeField(auto_now=True)


class ConsentRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=50)
    granted = models.BooleanField()
    policy_version = models.CharField(max_length=80)
    occurred_at = models.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Consent history is append-only")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)


class Restriction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="restriction_records")
    action_scope = models.CharField(max_length=100)
    reason = models.CharField(max_length=500)
    effective_from = models.DateTimeField(default=timezone.now)
    effective_until = models.DateTimeField(null=True, blank=True)
    staff_actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")

    class Meta:
        indexes = [models.Index(fields=["user", "action_scope"], name="identity_scope_lookup")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(effective_until__isnull=True)
                | models.Q(effective_until__gt=models.F("effective_from")),
                name="identity_valid_restriction_period",
            ),
        ]


class VerificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


class ProfileVerification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    kind = models.CharField(max_length=50)
    status = models.CharField(
        max_length=16, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    evidence_refs = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(status=VerificationStatus.VERIFIED, verified_at__isnull=False)
                    | models.Q(
                        status__in=[VerificationStatus.PENDING, VerificationStatus.REJECTED],
                        verified_at__isnull=True,
                    )
                ),
                name="identity_profile_verification_timestamp",
            ),
        ]


class AuthThrottle(models.Model):
    key = models.CharField(primary_key=True, max_length=64)
    window_start = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)


class AccountMail(models.Model):
    """Owner-local delivery intent. The challenge token is reconstructed on demand."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    challenge = models.OneToOneField(VerificationChallenge, on_delete=models.PROTECT)
    queued_at = models.DateTimeField(default=timezone.now)
    forwarded_at = models.DateTimeField(null=True, blank=True)


class GoogleFlow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    state_hash = digest_field()
    binding_hash = digest_field()
    return_path = models.CharField(max_length=1024)
    link_user = models.ForeignKey(User, on_delete=models.CASCADE, null=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True)


class StaffGrant(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    action_scope = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "action_scope"], name="identity_unique_staff_scope"
            ),
        ]


class IdentityEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.PROTECT)
    content = models.BinaryField(editable=False)
    created_at = models.DateTimeField(default=timezone.now)
    verification = models.ForeignKey(ProfileVerification, on_delete=models.PROTECT, null=True)
