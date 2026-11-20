"""Run the local Alpha on loopback with Marketplace's Django ORM."""

import argparse
import importlib.util
import os
import secrets
import sys
from http import HTTPStatus
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

ROOT = Path(__file__).resolve().parents[2]


class LocalServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--database", type=Path, default=ROOT / "artifacts/alpha/catalog.sqlite3")
    args = parser.parse_args()
    database = args.database.resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    dist = ROOT / "frontend/dist"
    if not (dist / "index.html").is_file():
        parser.error("Build frontend before starting the alpha.")
    os.environ.update(
        APP_ENV="local",
        KAPO_ALPHA_SQLITE=str(database),
        KAPO_ALPHA_PUBLISHING="1",
        DJANGO_SETTINGS_MODULE="kapo.settings",
        FRONTEND_ROOT=str(dist),
        MARKETPLACE_SERVICE_SECRET=secrets.token_urlsafe(48),
    )
    sys.path[:0] = [str(ROOT / "backend/marketplace"), str(ROOT / "packages/service-support")]
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application

    marketplace = get_wsgi_application()
    call_command("migrate", interactive=False, verbosity=0)
    from kapo.models import DemoListing

    if not DemoListing.objects.exists():
        call_command("loaddata", "alpha_catalog", verbosity=0)
    spec = importlib.util.spec_from_file_location(
        "alpha_gateway", ROOT / "backend/gateway/kapo/asgi.py"
    )
    assert spec and spec.loader
    gateway = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gateway)

    def app(environ, start_response):
        path = environ["PATH_INFO"]
        if (
            gateway.catalog_path(path)
            or path == "/api/alpha/listings"
            or path.startswith("/api/alpha/photos/")
        ):
            return marketplace(environ, start_response)
        status, headers, body = gateway.static_response(path, environ["REQUEST_METHOD"])
        start_response(
            f"{status} {HTTPStatus(status).phrase}", [(k.decode(), v.decode()) for k, v in headers]
        )
        return [body]

    with make_server("127.0.0.1", args.port, app, server_class=LocalServer) as server:
        print(f"KAPO Alpha: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
