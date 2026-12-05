from pathlib import Path
import importlib.util
import subprocess
import sys

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "postgres_database.py"
SPEC = importlib.util.spec_from_file_location("jalora_postgres_database", SCRIPT_PATH)
assert SPEC and SPEC.loader
postgres_database = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = postgres_database
SPEC.loader.exec_module(postgres_database)

PostgreSQLDatabaseError = postgres_database.PostgreSQLDatabaseError
normalize_database_url = postgres_database.normalize_database_url
validate_database_url = postgres_database.validate_database_url


def test_render_postgres_url_is_normalized():
    assert normalize_database_url(
        "postgres://user:pass@host:5432/jalora"
    ) == "postgresql://user:pass@host:5432/jalora"
    assert normalize_database_url(
        "postgresql+psycopg://user:pass@host:5432/jalora"
    ) == "postgresql://user:pass@host:5432/jalora"


def test_postgres_url_validation_rejects_sqlite():
    with pytest.raises(PostgreSQLDatabaseError, match="PostgreSQL"):
        validate_database_url("sqlite:///data/jalora.db")


def test_postgres_tool_environment_uses_target_credentials_not_inherited_source(
    monkeypatch,
):
    monkeypatch.setenv("PGPASSWORD", "source-password")
    monkeypatch.setenv("PGHOST", "source.example")

    environment = postgres_database._connection_environment(
        "postgresql://restore:target%40password@restore.example:5433/jalora_restore"
        "?sslmode=require"
    )

    assert environment["PGHOST"] == "restore.example"
    assert environment["PGPORT"] == "5433"
    assert environment["PGDATABASE"] == "jalora_restore"
    assert environment["PGUSER"] == "restore"
    assert environment["PGPASSWORD"] == "target@password"
    assert environment["PGSSLMODE"] == "require"


def test_restore_refuses_configured_application_database(tmp_path, monkeypatch):
    backup = tmp_path / "jalora.dump"
    backup.write_bytes(b"custom-pg-dump")
    monkeypatch.setattr(postgres_database, "require_tool", lambda name: name)

    with pytest.raises(PostgreSQLDatabaseError, match="different database"):
        postgres_database.restore(
            "postgresql://restore:secret@db.example:5432/jalora",
            backup,
            protected_database_url="postgresql://app:secret@db.example:5432/jalora",
        )


def test_restore_requires_empty_target_and_never_cleans_existing_objects(tmp_path, monkeypatch):
    backup = tmp_path / "jalora.dump"
    backup.write_bytes(b"custom-pg-dump")
    monkeypatch.setattr(postgres_database, "require_tool", lambda name: name)
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[0] == "psql":
            return subprocess.CompletedProcess(command, 0, stdout="3\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout=b"archive", stderr=b"")

    monkeypatch.setattr(postgres_database.subprocess, "run", fake_run)

    with pytest.raises(PostgreSQLDatabaseError, match="not empty"):
        postgres_database.restore(
            "postgresql://restore:secret@db.example:5432/jalora_restore",
            backup,
        )

    assert len(calls) == 2
    assert calls[0][1] == "--list"
    assert calls[1][0] == "psql"
    assert all("--clean" not in call and "--if-exists" not in call for call in calls)


def test_restore_targets_empty_separate_database_without_clean_flags(tmp_path, monkeypatch):
    backup = tmp_path / "jalora.dump"
    backup.write_bytes(b"custom-pg-dump")
    monkeypatch.setattr(postgres_database, "require_tool", lambda name: name)
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[0] == "psql":
            return subprocess.CompletedProcess(command, 0, stdout="0\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout=b"archive", stderr=b"")

    monkeypatch.setattr(postgres_database.subprocess, "run", fake_run)
    postgres_database.restore(
        "postgresql://restore:secret@db.example:5432/jalora_restore",
        backup,
        protected_database_url="postgresql://app:secret@db.example:5432/jalora",
    )

    restore_call = calls[2]
    assert restore_call[0] == "pg_restore"
    assert "--exit-on-error" in restore_call
    assert "--clean" not in restore_call
    assert "--if-exists" not in restore_call


def test_postgres_backup_script_can_resolve_test_destination(tmp_path, monkeypatch):
    monkeypatch.setattr(postgres_database, "require_tool", lambda name: name)
    calls = []

    class Completed:
        returncode = 0

    def fake_run(command, stdout=None, stderr=None, check=False, **kwargs):
        calls.append(command)
        if stdout is not None:
            stdout.write(b"custom-pg-dump")
        return Completed()

    monkeypatch.setattr(postgres_database.subprocess, "run", fake_run)
    destination = tmp_path / "jalora.dump"
    result = postgres_database.backup(
        "postgresql://user:pass@host:5432/jalora",
        destination,
    )
    assert result == destination
    assert destination.read_bytes() == b"custom-pg-dump"
    assert calls[0][0] == "pg_dump"
    assert "--format=custom" in calls[0]
    assert "--dbname" not in calls[0]


def test_full_alembic_postgresql_offline_sql_generation(tmp_path, monkeypatch):
    backend_dir = Path(__file__).resolve().parents[1]
    output = tmp_path / "jalora-postgresql-head.sql"
    env = dict(__import__("os").environ)
    env["JALORA_DATABASE_URL"] = (
        "postgresql+psycopg://offline:offline@127.0.0.1:5432/offline"
    )
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=backend_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    output.write_bytes(result.stdout)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    sql = output.read_text(encoding="utf-8")
    assert "CREATE TABLE" in sql
    assert "property_sources" in sql
    assert "property_source_sync_runs" in sql
