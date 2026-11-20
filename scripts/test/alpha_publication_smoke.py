"""Exercise the Alpha write, catalog and photo endpoints with an isolated database."""

import json
import re
import subprocess
import sys
from contextlib import contextmanager
from http.cookiejar import CookieJar
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ENDPOINT = "/api/alpha/listings"


def upload(color):
    data = BytesIO()
    Image.new("RGB", (80, 60), color).save(data, format="PNG")
    return SimpleUploadedFile("photo.png", data.getvalue(), content_type="image/png")


@contextmanager
def server(directory):
    log = directory / "server.log"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "scripts/dev/alpha_server.py"),
                "--port",
                "0",
                "--database",
                str(directory / "publication.sqlite3"),
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = monotonic() + 15
            while monotonic() < deadline and process.poll() is None:
                match = re.search(rb"KAPO Alpha: http://127\.0\.0\.1:(\d+)", log.read_bytes())
                if match:
                    yield f"http://localhost:{match[1].decode()}"
                    return
                sleep(0.05)
            raise RuntimeError(log.read_text(encoding="utf8", errors="replace"))
        finally:
            process.terminate()
            process.wait(timeout=5)


def http(origin):
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def request(path, status=200, *, data=None, token=None):
        headers = {}
        body = None
        if data is not None:
            headers.update({"Content-Type": MULTIPART_CONTENT, "Origin": origin})
            body = encode_multipart(BOUNDARY, data)
        if token:
            headers["X-CSRFToken"] = token
        try:
            result = opener.open(Request(origin + path, data=body, headers=headers), timeout=5)
        except HTTPError as error:
            result = error
        with result:
            content = result.read()
            assert result.status == status, (path, result.status, content[:200])
            return content, result.headers

    return request


def publish(origin):
    request = http(origin)
    _, headers = request("/sell")
    assert "img-src 'self' blob:" in headers["Content-Security-Policy"]
    category = json.loads(request("/api/v1/categories")[0])["items"][0]["id"]
    token = json.loads(request(ENDPOINT)[0])["csrf_token"]
    data = {
        "title": "Alpha publication smoke item",
        "description": "Listing created by the isolated test.",
        "category": category,
        "condition": "new",
        "location": "Kosice",
        "price": "35,90",
        "shipping": "true",
        "brand": "Example",
    }
    request(ENDPOINT, 403, data=data)
    assert json.loads(request(ENDPOINT, 400, data=data, token=token)[0])["code"] == "PHOTO_COUNT"
    invalid = SimpleUploadedFile("broken.png", b"not an image", content_type="image/png")
    content, _ = request(
        ENDPOINT, 400, data={**data, "photos": [upload("red"), invalid]}, token=token
    )
    assert json.loads(content)["code"] == "INVALID_PHOTO"
    assert len(json.loads(request("/api/v1/listings")[0])["items"]) == 12

    content, _ = request(
        ENDPOINT, 201, data={**data, "photos": [upload("red"), upload("blue")]}, token=token
    )
    return json.loads(content)["id"], category, data["title"]


def verify(origin, listing_id, category, title):
    request = http(origin)
    query = urlencode({"category": category})
    catalog = json.loads(request(f"/api/v1/listings?{query}")[0])["items"]
    assert catalog[0]["id"] == listing_id
    detail = json.loads(request(f"/api/v1/listings/{listing_id}")[0])
    assert detail["title"] == title
    assert detail["price"]["amount_cents"] == 3590 and detail["condition"] == "new"
    assert detail["attributes"] == {"brand": "Example"}
    assert detail["shipping_available"] and not detail["pickup_available"]
    assert [photo["position"] for photo in detail["gallery"]] == [0, 1]
    assert detail["image_url"] == catalog[0]["image_url"] == detail["gallery"][0]["url"]
    for photo, channel in zip(detail["gallery"], (0, 2), strict=True):
        content, headers = request(photo["url"])
        assert headers["Content-Type"] == "image/jpeg"
        with Image.open(BytesIO(content)) as image:
            assert image.size == (80, 60)
            assert image.getpixel((0, 0))[channel] > 240


def check():
    if not settings.configured:
        settings.configure(DEFAULT_CHARSET="utf-8")
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        with server(directory) as origin:
            item = publish(origin)
        with server(directory) as origin:
            verify(origin, *item)
    print("Alpha HTTP publishing passed: CSRF, multipart, restart persistence, catalog and photos.")


if __name__ == "__main__":
    check()
