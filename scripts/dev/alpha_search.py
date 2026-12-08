"""Launch the guest discovery Alpha with separate local SQLite databases."""

import argparse
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from secrets import token_urlsafe

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts" / "native-search"
APPROVED_FRONTEND = ROOT / "artifacts" / "frontend-active"
KEYS = (
    "MARKETPLACE_SERVICE_SECRET",
    "AI_SEARCH_SERVICE_SECRET",
    "AI_SEARCH_GATEWAY_KEY",
    "MARKETPLACE_AI_KEY",
    "IDENTITY_BROWSER_CSRF_KEY",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama-model", default="", help="Optional installed local Ollama model")
    parser.add_argument("--port", type=int, default=8080, help="Public loopback port")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.port in (18081, 18082):
        parser.error("Choose a port from 1 to 65535 other than the owner service ports.")
    ports = {"marketplace": 18081, "ai-search": 18082, "gateway": args.port}
    try:
        subprocess.run(["node", str(ROOT / "frontend/scripts/build.mjs")], check=True)
    except (OSError, subprocess.CalledProcessError):
        parser.error("Node and the approved frontend at artifacts/frontend-active are required.")
    for port in ports.values():
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                parser.error(f"Port {port} is unavailable.")

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    secret_file = ARTIFACTS / "local-keys.json"
    if not secret_file.exists():
        with secret_file.open("x", encoding="utf-8") as stream:
            json.dump({name: token_urlsafe(32) for name in KEYS}, stream)
    keys = json.loads(secret_file.read_text(encoding="utf-8"))
    base = {
        **os.environ,
        "APP_ENV": "local",
        "PROVIDER_MODE": "fake",
        "DJANGO_SETTINGS_MODULE": "kapo.settings",
    }
    for name in (*KEYS, "AI_SEARCH_IDENTITY_KEY"):
        base.pop(name, None)
    service_env = {
        "marketplace": {
            "MARKETPLACE_LOCAL_SQLITE": str(ARTIFACTS / "marketplace.sqlite3"),
            "MARKETPLACE_SUPPLY_ENABLED": "1",
            "MARKETPLACE_SERVICE_SECRET": keys["MARKETPLACE_SERVICE_SECRET"],
            "MARKETPLACE_AI_KEY": keys["MARKETPLACE_AI_KEY"],
        },
        "ai-search": {
            "AI_SEARCH_LOCAL_SQLITE": str(ARTIFACTS / "ai-search.sqlite3"),
            "AI_SEARCH_SERVICE_SECRET": keys["AI_SEARCH_SERVICE_SECRET"],
            "AI_SEARCH_GATEWAY_KEY": keys["AI_SEARCH_GATEWAY_KEY"],
            "MARKETPLACE_AI_KEY": keys["MARKETPLACE_AI_KEY"],
            "AI_SEARCH_MARKETPLACE_HOST": "127.0.0.1",
            "AI_SEARCH_MARKETPLACE_PORT": str(ports["marketplace"]),
            "AI_SEARCH_OLLAMA_URL": "http://127.0.0.1:11434",
            "AI_SEARCH_OLLAMA_MODEL": args.ollama_model,
            "AI_SEARCH_EMBEDDING_MODEL": "",
            "AI_MODEL": "fake",
        },
        "gateway": {
            "AI_SEARCH_GATEWAY_KEY": keys["AI_SEARCH_GATEWAY_KEY"],
            "IDENTITY_BROWSER_CSRF_KEY": keys["IDENTITY_BROWSER_CSRF_KEY"],
            "KAPO_IDENTITY_ENABLED": "0",
            "KAPO_SUPPLY_ENABLED": "0",
            "KAPO_ALPHA_CATALOG": "1",
            "KAPO_PUBLIC_ORIGIN": f"http://localhost:{args.port}",
            "FRONTEND_ROOT": str(APPROVED_FRONTEND),
            "GATEWAY_MARKETPLACE_HOST": "127.0.0.1",
            "GATEWAY_MARKETPLACE_PORT": str(ports["marketplace"]),
            "GATEWAY_AI_SEARCH_HOST": "127.0.0.1",
            "GATEWAY_AI_SEARCH_PORT": str(ports["ai-search"]),
        },
    }
    processes = []
    try:
        for service, port in ports.items():
            environment = {
                **base,
                **service_env[service],
                "PYTHONPATH": os.pathsep.join(
                    (str(ROOT / "backend" / service), str(ROOT / "packages/service-support"))
                ),
            }
            if service != "gateway":
                subprocess.run(
                    [sys.executable, "-m", "django", "migrate", "--noinput"],
                    env=environment,
                    check=True,
                )
            if service == "marketplace":
                subprocess.run(
                    [sys.executable, "-m", "django", "seed_catalog", "--categories-only"],
                    env=environment,
                    check=True,
                )
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "kapo.asgi:application",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--no-access-log",
                    ],
                    env=environment,
                )
            )
            if service == "ai-search":
                processes.append(
                    subprocess.Popen(
                        [sys.executable, "-m", "django", "work_search", "--poll"],
                        env=environment,
                    )
                )
        print(
            f"Guest discovery Alpha at http://localhost:{args.port} (Ctrl+C to stop).", flush=True
        )
        while all(process.poll() is None for process in processes):
            try:
                processes[-1].wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait()


if __name__ == "__main__":
    sys.exit(main())
