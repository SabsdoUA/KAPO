"""Server-side checks for chat uploads.

A browser's declared type and file name are never trusted. Photos are decoded and
re-encoded from pixels, which drops metadata such as GPS positions. Documents are
accepted only when their content matches one of a short list of formats, and Office
files must not carry macros.
"""

import re
import unicodedata
import zipfile
from dataclasses import dataclass
from io import BytesIO

MAX_BYTES = 10 * 1024 * 1024
IMAGE_EDGE = 2048
PREVIEW_EDGE = 480
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
# Extension, served type. Office Open XML and OpenDocument share the ZIP container.
OOXML = {
    "word/": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "xl/": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "ppt/": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
}
ODF = {
    b"application/vnd.oasis.opendocument.text": ("odt", "application/vnd.oasis.opendocument.text"),
    b"application/vnd.oasis.opendocument.spreadsheet": (
        "ods",
        "application/vnd.oasis.opendocument.spreadsheet",
    ),
}
TEXT_TYPES = {"txt": "text/plain; charset=utf-8", "csv": "text/csv; charset=utf-8"}


class Rejected(ValueError):
    """The upload is not an allowed, intact file. The code is shown to the sender."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Checked:
    kind: str
    name: str
    content_type: str
    data: bytes
    preview: bytes | None = None
    width: int | None = None
    height: int | None = None


def clean_name(raw, extension):
    base = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = unicodedata.normalize("NFC", base)
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] != "C")
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = re.sub(r"\s+", " ", stem).strip(" .") or "file"
    return f"{stem[: 110 - len(extension)]}.{extension}"


def _jpeg(image, edge):
    from PIL import Image

    copy = image.copy()
    copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    # Rebuild from pixels so no metadata or trailing bytes of the original survive.
    clean = Image.frombytes("RGB", copy.size, copy.tobytes())
    output = BytesIO()
    clean.save(output, format="JPEG", quality=86, optimize=True)
    return output.getvalue(), clean.size


def _image(data, name):
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(data), formats=IMAGE_FORMATS) as source:
            if source.width * source.height > 40_000_000:
                raise Rejected("PHOTO_TOO_LARGE")
            source.seek(0)
            source.load()
            rgb = ImageOps.exif_transpose(source).convert("RGB")
    except Image.DecompressionBombError:
        raise Rejected("PHOTO_TOO_LARGE") from None
    except (OSError, SyntaxError, ValueError):
        raise Rejected("INVALID_PHOTO") from None
    full, (width, height) = _jpeg(rgb, IMAGE_EDGE)
    preview, _ = _jpeg(rgb, PREVIEW_EDGE)
    return Checked("image", clean_name(name, "jpg"), "image/jpeg", full, preview, width, height)


def _zip_document(data, name):
    try:
        archive = zipfile.ZipFile(BytesIO(data))
        entries = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError):
        raise Rejected("UNSUPPORTED_FILE") from None
    if len(entries) > 3000 or sum(item.file_size for item in entries) > 200 * 1024 * 1024:
        raise Rejected("UNSUPPORTED_FILE")
    names = [item.filename for item in entries]
    lowered = [value.lower() for value in names]
    if any(
        value.endswith(("vbaproject.bin", ".bin")) or "macros/" in value or "basic/" in value
        for value in lowered
    ):
        raise Rejected("MACROS_NOT_ALLOWED")
    if "[Content_Types].xml" in names:
        for prefix, (extension, served) in OOXML.items():
            if any(value.startswith(prefix) for value in names):
                return Checked("file", clean_name(name, extension), served, data)
    if names and names[0] == "mimetype":
        try:
            declared = archive.read("mimetype").strip()
        except (KeyError, OSError, zipfile.BadZipFile):
            declared = b""
        if declared in ODF:
            extension, served = ODF[declared]
            return Checked("file", clean_name(name, extension), served, data)
    raise Rejected("UNSUPPORTED_FILE")


def _text(data, name):
    if len(data) > 2 * 1024 * 1024 or b"\x00" in data:
        raise Rejected("UNSUPPORTED_FILE")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise Rejected("UNSUPPORTED_FILE") from None
    extension = "csv" if (name or "").lower().endswith(".csv") else "txt"
    return Checked("file", clean_name(name, extension), TEXT_TYPES[extension], data)


def check(data: bytes, name: str) -> Checked:
    if not 0 < len(data) <= MAX_BYTES:
        raise Rejected("FILE_TOO_LARGE" if data else "EMPTY_FILE")
    head = data[:16]
    if (
        head.startswith(b"\xff\xd8\xff")
        or head.startswith(b"\x89PNG\r\n\x1a\n")
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
        or head.startswith((b"GIF87a", b"GIF89a"))
    ):
        return _image(data, name)
    if head.startswith(b"%PDF-"):
        if b"%%EOF" not in data[-2048:]:
            raise Rejected("UNSUPPORTED_FILE")
        return Checked("file", clean_name(name, "pdf"), "application/pdf", data)
    if head.startswith(b"PK\x03\x04"):
        return _zip_document(data, name)
    lowered = (name or "").lower()
    if lowered.endswith((".txt", ".csv")):
        return _text(data, name)
    raise Rejected("UNSUPPORTED_FILE")
