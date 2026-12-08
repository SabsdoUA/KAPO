"""Short-lived cache for the public category index."""

import json
from functools import lru_cache

from django.conf import settings
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

CATEGORY_CACHE_SECONDS = 30


@lru_cache(maxsize=1)
def _client(url):
    return Redis.from_url(
        url,
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
        retry=Retry(NoBackoff(), 0),
    )


def category_page(scope, load):
    url = getattr(settings, "MARKETPLACE_REDIS_URL", "")
    if not url:
        return load()

    key = f"marketplace:category-page:v1:{scope}"
    try:
        client = _client(url)
        cached = client.get(key)
        if cached is not None:
            items, has_next = json.loads(cached)
            if isinstance(items, list) and isinstance(has_next, bool):
                return items, has_next
    except (RedisError, TypeError, ValueError):
        return load()

    result = load()
    try:
        client.set(key, json.dumps(result), ex=CATEGORY_CACHE_SECONDS)
    except RedisError:
        pass
    return result


def invalidate_categories():
    url = getattr(settings, "MARKETPLACE_REDIS_URL", "")
    if url:
        _client(url).delete(
            "marketplace:category-page:v1:categories",
            "marketplace:category-page:v1:supply.categories",
        )
