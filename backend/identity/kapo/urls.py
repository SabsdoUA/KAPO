from django.urls import path
from kapo_support.service import readiness

from .api import accounts

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/auth/register", accounts.register),
    path("api/v1/auth/verify-email", accounts.verify_email),
    path("api/v1/auth/verify-email/resend", accounts.resend_verification),
    path("api/v1/auth/login", accounts.login),
    path("api/v1/auth/logout", accounts.logout),
    path("api/v1/auth/recovery", accounts.recovery),
    path("api/v1/auth/reset-password", accounts.reset_password),
    path("api/v1/auth/google/start", accounts.google_start),
    path("api/v1/auth/google/callback", accounts.google_callback),
    path("api/v1/me", accounts.account),
    path("api/v1/me/profile", accounts.private_profile),
    path("api/v1/me/profile/avatar", accounts.private_avatar),
    path("api/v1/me/preferences", accounts.preferences),
    path("api/v1/me/recommendation-history", accounts.clear_history),
    path("api/v1/me/recommendation-history/<uuid:operation>", accounts.history_status),
    path("api/v1/me/profile-verification", accounts.profile_verification),
    path("api/v1/me/profile-verification/evidence", accounts.upload_evidence),
    path("api/v1/profiles/<uuid:user_id>", accounts.public_profile),
    path("api/v1/ops/users/<uuid:user_id>/restrictions", accounts.restrict_user),
    path("internal/v1/identity/authorize", accounts.authorize),
    path("internal/v1/identity/display-names", accounts.display_names),
    path("internal/v1/identity/saved-match-recipient", accounts.saved_match_recipient),
    path("internal/v1/identity/resolve-session", accounts.resolve),
    path("internal/v1/identity/account-mail/next", accounts.next_account_mail),
    path("internal/v1/identity/account-mail/<uuid:mail_id>/ack", accounts.acknowledge_account_mail),
    path("internal/v1/identity/account-mail/<uuid:mail_id>/context", accounts.account_mail_context),
]
