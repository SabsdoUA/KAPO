"""Local Alpha publishing and sanitized upload storage."""

import re
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

from django import forms
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_safe

from .models import AlphaPhoto, AlphaPublication, DemoCategory, DemoListing

MAX_PHOTOS = 10
MAX_UPLOAD = 10 * 1024 * 1024
MAX_BODY = 32 * 1024 * 1024
MAX_PIXELS = 25_000_000


class PublicationForm(forms.Form):
    title = forms.CharField(max_length=180)
    description = forms.CharField(max_length=5000)
    category = forms.ModelChoiceField(queryset=DemoCategory.objects.all())
    condition = forms.ChoiceField(choices=[("new", "New"), ("used", "Used")])
    location = forms.CharField(max_length=100)
    brand = forms.CharField(max_length=80, required=False)
    model = forms.CharField(max_length=80, required=False)
    pickup = forms.BooleanField(required=False)
    shipping = forms.BooleanField(required=False)
    price = forms.CharField()

    def clean_price(self):
        price = self.cleaned_data["price"].replace(",", ".")
        if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", price):
            raise forms.ValidationError("INVALID_PRICE")
        return int(Decimal(price) * 100)

    def clean(self):
        data = super().clean()
        if not data.get("pickup") and not data.get("shipping"):
            self.add_error("pickup", "HANDOVER_REQUIRED")
        return data


def sanitize_image(upload):
    # Import only for the opt-in local profile.
    from PIL import Image, ImageOps

    if not 0 < upload.size <= MAX_UPLOAD:
        raise ValueError("PHOTO_SIZE")
    try:
        with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PIXELS or getattr(source, "is_animated", False):
                raise ValueError("INVALID_PHOTO")
            source.load()
            resized = ImageOps.exif_transpose(source).convert("RGB")
            resized.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            # Rebuild from pixels to discard metadata and original file contents.
            clean = Image.frombytes("RGB", resized.size, resized.tobytes())
            output = BytesIO()
            clean.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("INVALID_PHOTO") from exc


@never_cache
@require_http_methods(["GET", "POST"])
def publish(request):
    if not getattr(settings, "ALPHA_PUBLISHING", False):
        return JsonResponse({"code": "NOT_FOUND"}, status=404)
    if request.method == "POST":
        if request.content_type != "multipart/form-data":
            return JsonResponse({"code": "MULTIPART_REQUIRED"}, status=415)
        length = request.META.get("CONTENT_LENGTH", "")
        if not length.isdecimal() or not 0 < int(length) <= MAX_BODY:
            return JsonResponse({"code": "UPLOAD_TOO_LARGE"}, status=413)
    return publish_with_csrf(request)


@csrf_protect
def publish_with_csrf(request):
    if request.method == "GET":
        return JsonResponse({"csrf_token": get_token(request)})

    form = PublicationForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"code": "INVALID_FIELDS", "fields": list(form.errors)}, status=400)

    uploads = request.FILES.getlist("photos")
    if not 1 <= len(uploads) <= MAX_PHOTOS:
        return JsonResponse({"code": "PHOTO_COUNT"}, status=400)
    try:
        images = [sanitize_image(upload) for upload in uploads]
    except ValueError as exc:
        return JsonResponse({"code": str(exc)}, status=400)

    data = form.cleaned_data
    listing_id = uuid4()
    photo_ids = [uuid4() for _ in images]
    with transaction.atomic():
        listing = DemoListing.objects.create(
            id=listing_id,
            revision_id=uuid4(),
            category=data["category"],
            title=data["title"],
            cents=data["price"],
            location=data["location"],
            description=data["description"],
            image=reverse("alpha-photo", args=[photo_ids[0]]),
            seller="KAPO Alpha",
            seller_id=uuid4(),
            created_at=timezone.now(),
            popularity=0,
            position=0,
        )
        publication = AlphaPublication.objects.create(
            listing=listing,
            condition=data["condition"],
            pickup=data["pickup"],
            shipping=data["shipping"],
            attributes={key: data[key] for key in ("brand", "model") if data[key]},
        )
        AlphaPhoto.objects.bulk_create(
            AlphaPhoto(id=photo_id, publication=publication, position=position, content=content)
            for position, (photo_id, content) in enumerate(zip(photo_ids, images, strict=True))
        )
    return JsonResponse({"id": str(listing_id)}, status=201)


@require_safe
def photo(request, photo_id):
    if not getattr(settings, "ALPHA_PUBLISHING", False):
        return HttpResponse(status=404)
    image = AlphaPhoto.objects.filter(pk=photo_id).values_list("content", flat=True).first()
    if image is None:
        return HttpResponse(status=404)
    return HttpResponse(
        image,
        content_type="image/jpeg",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=86400, immutable",
        },
    )
