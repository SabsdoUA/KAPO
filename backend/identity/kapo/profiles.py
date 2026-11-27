"""Private profile data belonging to one authenticated Identity account."""

import json
import re
import unicodedata

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.db.models import BooleanField, Case, Value, When
from django.http import HttpResponse, JsonResponse
from kapo_support.images import sanitize_image

LIMITS = {
    "username": 30,
    "first_name": 80,
    "last_name": 80,
    "phone": 32,
    "country": 80,
    "city": 100,
    "shipping_address": 250,
    "postal_code": 20,
}
MAX_IMAGE = 4 * 1024 * 1024


def error(code, status, field=None):
    return JsonResponse({"code": code, "field": field}, status=status)


def parse_update(request):
    if request.content_type != "application/json":
        return None, None, error("format", 415)
    size = request.META.get("CONTENT_LENGTH", "")
    if not size.isdecimal() or not 0 < int(size) <= 8192:
        return None, None, error("size", 413)
    try:
        data = json.loads(request.body)
    except (UnicodeError, ValueError):
        return None, None, error("format", 400)
    if (
        not isinstance(data, dict)
        or set(data) != set(LIMITS) | {"revision"}
        or type(data["revision"]) is not int
    ):
        return None, None, error("fields", 400)
    values = {}
    for key, limit in LIMITS.items():
        value = data[key]
        if not isinstance(value, str):
            return None, None, error("invalid", 400, key)
        value = unicodedata.normalize("NFC", value.strip())
        if len(value) > limit or any(unicodedata.category(c).startswith("C") for c in value):
            return None, None, error("invalid", 400, key)
        values[key] = value
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,30}", values["username"]):
        return None, None, error("username", 400, "username")
    phone = values["phone"]
    if phone and (
        not re.fullmatch(r"\+?[0-9 ()-]+", phone) or not 7 <= sum(c.isdigit() for c in phone) <= 15
    ):
        return None, None, error("phone", 400, "phone")
    return values, data["revision"], None


def parse_avatar(request):
    size = request.META.get("CONTENT_LENGTH", "")
    if not size.isdecimal() or not 0 < int(size) <= MAX_IMAGE:
        return None, error("size", 413)
    try:
        return (
            sanitize_image(
                SimpleUploadedFile("avatar", request.read(int(size))),
                max_bytes=MAX_IMAGE,
                edge=384,
            ),
            None,
        )
    except ValueError:
        return None, error("image", 400)


def _display(user_id, email, username, revision, has_avatar):
    fallback = email.partition("@")[0]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,30}", fallback):
        fallback = f"kapo_{user_id.hex[:12]}"
    return {
        "username": username or fallback,
        "avatar_url": f"/api/v1/me/profile/avatar?v={revision}" if has_avatar else None,
    }


def account_display(user_id, email):
    from .models import PrivateProfile

    row = (
        PrivateProfile.objects.filter(user_id=user_id)
        .annotate(
            has_avatar=Case(
                When(avatar__isnull=False, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )
        .values_list("username", "revision", "has_avatar")
        .first()
    )
    return _display(user_id, email, *(row or ("", 1, False)))


def _profile_response(user, profile):
    data = {key: getattr(profile, key) for key in LIMITS}
    data.update(
        _display(
            user.pk, user.email, profile.username, profile.revision, profile.avatar is not None
        ),
        revision=profile.revision,
        email=user.email,
    )
    return JsonResponse(data)


def private_profile(request, owner):
    from .models import PrivateProfile, User

    if request.method == "GET":
        user = User.objects.filter(pk=owner).first()
        if user is None:
            return error("session", 401)
        row = PrivateProfile.objects.filter(user=user).first() or PrivateProfile(user=user)
        return _profile_response(user, row)

    values, revision, failure = parse_update(request)
    if failure is not None:
        return failure
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=owner).first()
            if user is None:
                return error("session", 401)
            row = PrivateProfile.objects.filter(user=user).first() or PrivateProfile(user=user)
            if row.revision != revision:
                return error("stale", 409)
            for key, value in values.items():
                setattr(row, key, value)
            row.revision += 1
            row.save()
    except IntegrityError:
        if (
            PrivateProfile.objects.filter(username__iexact=values["username"])
            .exclude(user_id=owner)
            .exists()
        ):
            return error("taken", 409, "username")
        raise
    return _profile_response(user, row)


def private_avatar(request, owner):
    from .models import PrivateProfile, User

    if request.method in {"GET", "HEAD"}:
        image = (
            PrivateProfile.objects.filter(user_id=owner).values_list("avatar", flat=True).first()
        )
        if image is None:
            return error("not_found", 404)
        return HttpResponse(
            image if request.method == "GET" else b"",
            content_type="image/jpeg",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    image = None
    if request.method == "PUT":
        image, failure = parse_avatar(request)
        if failure is not None:
            return failure
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=owner).first()
        if user is None:
            return error("session", 401)
        row = PrivateProfile.objects.filter(user=user).first() or PrivateProfile(user=user)
        if request.headers.get("If-Match") != str(row.revision):
            return error("stale", 409)
        row.avatar = image
        row.revision += 1
        row.save()
    return _profile_response(user, row)
