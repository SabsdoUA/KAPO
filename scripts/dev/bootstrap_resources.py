"""Idempotent provisioning inside the isolated local Compose network."""

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

OWNERS = (
    "identity",
    "marketplace",
    "ai_search",
    "messaging",
    "commerce",
    "moderation",
    "notifications",
)


def owner_connection(owner: str, url: str) -> dict[str, str]:
    parsed = urlsplit(url)
    if (
        owner not in OWNERS
        or parsed.scheme != "postgresql"
        or parsed.hostname != "postgres"
        or parsed.port not in (None, 5432)
        or parsed.username != owner
        or parsed.path != f"/{owner}_db"
        or not parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"Invalid local database ownership configuration for {owner}")
    return {
        "host": "postgres",
        "dbname": f"{owner}_db",
        "user": owner,
        "password": unquote(parsed.password),
    }


def main() -> None:
    import boto3
    import psycopg
    from botocore.exceptions import ClientError
    from psycopg import sql

    if os.environ.get("APP_ENV") not in ("local", "test"):
        raise ValueError("Resource provisioning is restricted to local/test environments")
    connections = {
        owner: owner_connection(owner, os.environ[f"{owner.upper()}_DATABASE_URL"])
        for owner in OWNERS
    }
    with psycopg.connect(
        host="postgres",
        dbname="postgres",
        user="kapo_admin",
        password=os.environ["POSTGRES_ADMIN_PASSWORD"],
        autocommit=True,
    ) as admin:
        admin.execute("SELECT pg_advisory_lock(741901)")
        for owner, configuration in connections.items():
            if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (owner,)).fetchone():
                admin.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(owner)))
            admin.execute(
                sql.SQL(
                    "ALTER ROLE {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}"
                ).format(sql.Identifier(owner), sql.Literal(configuration["password"]))
            )
            database = configuration["dbname"]
            if not admin.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
            ).fetchone():
                admin.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(database), sql.Identifier(owner)
                    )
                )
            admin.execute(
                sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
            )
            for other in OWNERS:
                if (
                    other != owner
                    and admin.execute(
                        "SELECT 1 FROM pg_roles WHERE rolname=%s", (other,)
                    ).fetchone()
                ):
                    admin.execute(
                        sql.SQL("REVOKE ALL ON DATABASE {} FROM {}").format(
                            sql.Identifier(database), sql.Identifier(other)
                        )
                    )
            with psycopg.connect(**configuration) as owned:
                owned.execute(Path("/app/database-init.sql").read_text())
                owned.execute("SELECT 1")
            if owner == "ai_search":
                with psycopg.connect(
                    host="postgres",
                    dbname=database,
                    user="kapo_admin",
                    password=os.environ["POSTGRES_ADMIN_PASSWORD"],
                ) as extension_admin:
                    extension_admin.execute("CREATE EXTENSION IF NOT EXISTS vector")
        for database in ("postgres", "template1"):
            admin.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(database)
                )
            )
    endpoint = os.environ["S3_ENDPOINT"]
    if endpoint != "http://object-storage:8333":
        raise ValueError("Only the local object-storage endpoint is allowed")
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=os.environ["S3_ACCESS_KEY"],
        aws_secret_access_key=os.environ["S3_SECRET_KEY"],
    )
    for bucket in ("kapo-originals", "kapo-derivatives"):
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            client.create_bucket(Bucket=bucket)
        client.head_bucket(Bucket=bucket)
    print("Seven owner databases and two authenticated object buckets are ready.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Provider/connection exception strings can contain connection credentials.
        print(f"Local provisioning failed: {type(error).__name__}")
        raise SystemExit(1) from None
