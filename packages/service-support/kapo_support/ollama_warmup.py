"""Keep selected models ready on the dedicated local Ollama runner."""

import json
import logging
import os
from http.client import HTTPConnection, HTTPException
from threading import Thread
from time import sleep
from typing import Any
from urllib.parse import urlsplit

LOGGER = logging.getLogger(__name__)
LOCAL_RUNNERS = {"http://ollama:11434", "http://kapo-local-ollama:11434"}


def keep_alive(endpoint: str) -> int | str:
    if endpoint.rstrip("/") in LOCAL_RUNNERS and os.getenv("KAPO_OLLAMA_KEEP_RESIDENT") == "1":
        return -1
    return "30m"


def model_options(**options: Any) -> dict[str, Any]:
    """Generation options with the operator's CPU thread count for the local runner.

    Ollama reloads a model whenever the thread count changes, so every caller of a model
    sends the same value. On a shared CPU host fewer threads than cores avoid the stalls
    that a busy core causes for every other thread."""
    threads = os.getenv("KAPO_OLLAMA_THREADS", "")
    if threads.isdigit() and 0 < int(threads) <= 64:
        options["num_thread"] = int(threads)
    return options


def start_warmup(
    endpoint: str, model: str, *, embedding: bool = False, num_ctx: int = 2048
) -> None:
    if not model or model.endswith(("-cloud", ":cloud")) or keep_alive(endpoint) != -1:
        return

    host = urlsplit(endpoint).hostname or "ollama"

    def serve() -> None:
        name = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
        while True:
            try:
                running = _request(host, "/api/ps", timeout=3)
                if not any(row["name"] == name for row in running["models"]):
                    payload = {"model": model, "keep_alive": -1}
                    if embedding:
                        _request(host, "/api/embed", {**payload, "input": "KAPO"}, timeout=60)
                    else:
                        _request(
                            host,
                            "/api/chat",
                            {
                                **payload,
                                "messages": [],
                                "stream": False,
                                "options": model_options(num_ctx=num_ctx),
                            },
                            timeout=60,
                        )
                    LOGGER.info("Local Ollama model preloaded: %s", name)
            except (OSError, HTTPException, ValueError, KeyError, TypeError):
                LOGGER.warning("Local Ollama warm-up will retry: %s", name)
            sleep(30)

    Thread(target=serve, name="ollama-warmup", daemon=True).start()


def _request(
    host: str, path: str, payload: dict[str, Any] | None = None, *, timeout: int
) -> dict[str, Any]:
    connection = HTTPConnection(host, 11434, timeout=timeout)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request(
                "POST", path, json.dumps(payload), {"Content-Type": "application/json"}
            )
        result = connection.getresponse()
        if result.status != 200:
            raise ValueError("Local runner unavailable")
        data = json.loads(result.read(65536))
        if not isinstance(data, dict):
            raise ValueError("Invalid local runner response")
        return data
    finally:
        connection.close()
