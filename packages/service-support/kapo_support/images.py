"""Decode local uploads and return a metadata-free JPEG."""

from io import BytesIO

from django.core.files.uploadedfile import UploadedFile


def sanitize_image(
    upload: UploadedFile,
    *,
    max_bytes: int = 10 * 1024 * 1024,
    edge: int = 1600,
    formats: tuple[str, ...] = ("JPEG", "PNG", "WEBP"),
) -> bytes:
    # Import only for the opt-in local profile.
    from PIL import Image, ImageOps

    if upload.size is None or not 0 < upload.size <= max_bytes:
        raise ValueError("PHOTO_SIZE")
    try:
        with Image.open(upload, formats=formats) as source:
            if source.width * source.height > 25_000_000 or getattr(source, "is_animated", False):
                raise ValueError("INVALID_PHOTO")
            source.load()
            resized = ImageOps.exif_transpose(source).convert("RGB")
            resized.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            # Rebuild from pixels to discard metadata and original file contents.
            clean = Image.frombytes("RGB", resized.size, resized.tobytes())
            output = BytesIO()
            clean.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("INVALID_PHOTO") from exc
