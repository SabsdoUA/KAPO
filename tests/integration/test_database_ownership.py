"""Exercise actual PostgreSQL roles, not mocked permission checks."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECK = """
import os
from urllib.parse import urlsplit, unquote
import psycopg
owners = ('identity','marketplace','ai_search','messaging','commerce','moderation','notifications')
for owner in owners:
    url = urlsplit(os.environ[owner.upper() + '_DATABASE_URL'])
    kwargs = dict(host='postgres', user=owner, password=unquote(url.password), connect_timeout=3)
    with psycopg.connect(dbname=owner + '_db', **kwargs) as connection:
        with connection.cursor() as cursor:
            cursor.execute('CREATE TABLE kapo_isolation_probe (id integer)')
            cursor.execute('INSERT INTO kapo_isolation_probe VALUES (1)')
            cursor.execute('SELECT count(*) FROM kapo_isolation_probe')
            assert cursor.fetchone() == (1,)
        connection.rollback()
    for other in owners:
        if other == owner:
            continue
        try:
            connection = psycopg.connect(dbname=other + '_db', **kwargs)
        except psycopg.OperationalError:
            continue
        connection.close()
        raise AssertionError('Cross-owner connection was permitted')
print('Seven owner transactions passed; all 42 cross-owner connections denied.')
"""


def test_seven_owner_databases_reject_cross_connections():
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "kapo-local_default",
            "--env-file",
            str(ROOT / ".env"),
            "kapo-backend:local",
            "python",
            "-c",
            CHECK,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, "Database isolation probe failed; inspect local role setup."
    assert "42 cross-owner connections denied" in result.stdout


def test_readiness_uses_owner_database_and_fails_closed():
    code = """
import os
from unittest.mock import patch
from django.conf import settings
from django.db import DatabaseError
from kapo_support.service import service_settings, readiness
settings.configure(**service_settings('identity', os.environ))
assert readiness(None).status_code == 200
with patch('django.db.connection.cursor', side_effect=DatabaseError('private details')):
    response = readiness(None)
    assert response.status_code == 503
    assert b'private details' not in response.content
print('Owner readiness and failure redaction passed.')
"""
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "kapo-local_default",
            "--env-file",
            str(ROOT / ".env"),
            "kapo-backend:local",
            "python",
            "-c",
            code,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, "Service readiness probe failed."
