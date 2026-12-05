#!/usr/bin/env python3
"""PostgreSQL backup and restore helpers for Render deployments."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit


class PostgreSQLDatabaseError(RuntimeError):
    pass


def normalize_database_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql+psycopg://"):
        return "postgresql://" + url[len("postgresql+psycopg://"):]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql://" + url[len("postgresql+psycopg2://"):]
    return url


def validate_database_url(url: str) -> str:
    normalized = normalize_database_url(url)
    parsed = urlsplit(normalized)
    if parsed.scheme not in {"postgresql"} or not parsed.hostname or not parsed.path.strip("/"):
        raise PostgreSQLDatabaseError(
            "A PostgreSQL URL with a database name is required."
        )
    return normalized


def _database_identity(url: str) -> tuple[str, int, str]:
    parsed = urlsplit(validate_database_url(url))
    return (
        parsed.hostname.lower(),
        parsed.port or 5432,
        unquote(parsed.path.strip("/")),
    )


def _connection_environment(url: str) -> dict[str, str]:
    parsed = urlsplit(validate_database_url(url))
    environment = os.environ.copy()
    for name in (
        "PGHOST",
        "PGPORT",
        "PGDATABASE",
        "PGUSER",
        "PGPASSWORD",
        "PGSERVICE",
        "PGSERVICEFILE",
    ):
        environment.pop(name, None)
    environment["PGHOST"] = parsed.hostname or ""
    environment["PGPORT"] = str(parsed.port or 5432)
    environment["PGDATABASE"] = unquote(parsed.path.strip("/"))
    if parsed.username is not None:
        environment["PGUSER"] = unquote(parsed.username)
    if parsed.password is not None:
        environment["PGPASSWORD"] = unquote(parsed.password)
    query_environment = {
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
        "connect_timeout": "PGCONNECT_TIMEOUT",
        "application_name": "PGAPPNAME",
        "options": "PGOPTIONS",
        "target_session_attrs": "PGTARGETSESSIONATTRS",
        "channel_binding": "PGCHANNELBINDING",
    }
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        variable = query_environment.get(key)
        if variable is None:
            raise PostgreSQLDatabaseError(
                f"Unsupported PostgreSQL connection URL option: {key}"
            )
        environment[variable] = value
    return environment


def _require_distinct_database(target_url: str, protected_url: str) -> None:
    if protected_url:
        target_identity = _database_identity(target_url)
        protected_identity = _database_identity(protected_url)
        if (
            target_identity == protected_identity
            or (
                target_identity[:2] == protected_identity[:2]
                and target_identity[2] == protected_identity[2]
            )
        ):
            raise PostgreSQLDatabaseError(
                "Restore target must be a different database from JALORA_DATABASE_URL."
            )


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise PostgreSQLDatabaseError(
            f"{name} is not installed or not on PATH."
        )
    return path


def backup(database_url: str, destination: Path) -> Path:
    database_url = validate_database_url(database_url)
    pg_dump = require_tool("pg_dump")
    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise PostgreSQLDatabaseError(
            f"Backup destination already exists: {destination}"
        )
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.unlink(missing_ok=True)
    try:
        with temporary.open("wb") as output:
            subprocess.run(
                [pg_dump, "--format=custom", "--no-owner", "--no-privileges"],
                env=_connection_environment(database_url),
                stdout=output,
                stderr=subprocess.PIPE,
                check=True,
            )
        if temporary.stat().st_size == 0:
            raise PostgreSQLDatabaseError("pg_dump produced an empty backup.")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def restore(
    target_database_url: str,
    source: Path,
    protected_database_url: str = "",
) -> None:
    target_database_url = validate_database_url(target_database_url)
    if protected_database_url:
        _require_distinct_database(target_database_url, protected_database_url)
    pg_restore = require_tool("pg_restore")
    psql = require_tool("psql")
    source = source.expanduser().resolve()
    if not source.is_file():
        raise PostgreSQLDatabaseError(f"Backup file not found: {source}")
    subprocess.run(
        [pg_restore, "--list", str(source)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    emptiness_query = (
        "SELECT "
        "(SELECT count(*) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') "
        "AND n.nspname NOT LIKE 'pg_toast%' "
        "AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')) "
        "+ (SELECT count(*) FROM pg_namespace "
        "WHERE nspname NOT IN ('pg_catalog', 'information_schema', 'public') "
        "AND nspname NOT LIKE 'pg_toast%')"
    )
    empty_check = subprocess.run(
        [psql, "--no-psqlrc", "--tuples-only", "--no-align",
         "--command", emptiness_query],
        env=_connection_environment(target_database_url),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    try:
        object_count = int(empty_check.stdout.strip())
    except ValueError as exc:
        raise PostgreSQLDatabaseError(
            "Could not verify that the restore target database is empty."
        ) from exc
    if object_count != 0:
        raise PostgreSQLDatabaseError(
            "Restore target database is not empty; no data was restored."
        )
    subprocess.run(
        [pg_restore, "--exit-on-error", "--no-owner", "--no-privileges",
         str(source)],
        env=_connection_environment(target_database_url),
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    backup_parser = sub.add_parser("backup")
    backup_parser.add_argument("--destination", default=None)
    restore_parser = sub.add_parser("restore")
    restore_parser.add_argument("source")
    restore_parser.add_argument("--target-database-url", required=True)
    restore_parser.add_argument("--confirm-target-is-empty", action="store_true")
    args = parser.parse_args()

    database_url = os.environ.get("JALORA_DATABASE_URL", "")
    try:
        if args.command == "backup":
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            destination = Path(args.destination) if args.destination else Path(
                f"jalora-postgres-{stamp}.dump"
            )
            print(backup(database_url, destination))
        else:
            if not args.confirm_target_is_empty:
                raise PostgreSQLDatabaseError(
                    "Pass --confirm-target-is-empty only after selecting a separate "
                    "database intended for restore."
                )
            if not database_url:
                raise PostgreSQLDatabaseError(
                    "Set JALORA_DATABASE_URL to the protected source database "
                    "before restoring into a separate target."
                )
            restore(
                args.target_database_url,
                Path(args.source),
                protected_database_url=database_url,
            )
            print("PostgreSQL restore completed into a verified empty target database.")
        return 0
    except PostgreSQLDatabaseError as exc:
        print(f"PostgreSQL database operation failed: {exc}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print(
            "PostgreSQL database operation failed: pg utility exited with "
            f"status {exc.returncode}.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
