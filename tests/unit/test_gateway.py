import asyncio
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def request(path, monkeypatch, tmp_path, method="GET"):
    (tmp_path / "index.html").write_text("KAPO")
    monkeypatch.setenv("FRONTEND_ROOT", str(tmp_path))
    spec = importlib.util.spec_from_file_location("gateway", ROOT / "backend/gateway/kapo/asgi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    events = []

    async def send(event):
        events.append(event)

    asyncio.run(module.application({"type": "http", "path": path, "method": method}, None, send))
    return events


def test_health_and_static_entry(monkeypatch, tmp_path):
    assert request("/health/live", monkeypatch, tmp_path)[0]["status"] == 200
    assert request("/", monkeypatch, tmp_path)[1]["body"] == b"KAPO"


def test_api_cannot_fall_back_to_successful_html(monkeypatch, tmp_path):
    assert request("/api/accounts", monkeypatch, tmp_path)[0]["status"] == 404
    assert request("/api", monkeypatch, tmp_path)[0]["status"] == 404


def test_traversal_and_mutation_are_denied(monkeypatch, tmp_path):
    assert request("/../.env", monkeypatch, tmp_path)[0]["status"] == 404
    assert request("/", monkeypatch, tmp_path, "POST")[0]["status"] == 405


def test_head_has_no_body(monkeypatch, tmp_path):
    assert request("/", monkeypatch, tmp_path, "HEAD")[1]["body"] == b""
