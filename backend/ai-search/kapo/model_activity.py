"""Let background model work yield to buyers' searches across processes.

On a CPU host the local model answers one request at a time, so a search turn holds a
shared PostgreSQL advisory lock while it runs, and background work asks whether any turn
holds it before and while it uses the model. Search turns never wait for each other."""

from contextlib import contextmanager

from django.db import DatabaseError, connection

SEARCH_LOCK = 0x4B41504F


@contextmanager
def search_running():
    if connection.vendor != "postgresql":
        yield
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock_shared(%s)", [SEARCH_LOCK])
    try:
        yield
    finally:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock_shared(%s)", [SEARCH_LOCK])
        except DatabaseError:
            # A closed connection has already released the lock.
            connection.close()


def search_waiting():
    """True while a buyer's search turn is running in any process."""
    if connection.vendor != "postgresql":
        return False
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [SEARCH_LOCK])
        (free,) = cursor.fetchone()
        if free:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [SEARCH_LOCK])
    return not free
