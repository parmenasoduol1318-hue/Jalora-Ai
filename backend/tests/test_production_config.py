from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.config import Settings, validate_settings


def _production_settings(tmp_path, **overrides) -> Settings:
    values = {
        "env": "production",
        "database_url": "postgresql://postgres.example/jalora",
        "jwt_secret": "jwt-secret-with-at-least-32-characters",
        "credentials_encryption_key": None,
        "redis_url": "redis://redis.example:6379/0",
        "cors_origins": "https://jalora.vercel.app",
        "public_base_url": "https://jalora-api.onrender.com",
        "frontend_base_url": "https://jalora.vercel.app",
        "openai_api_key": "test-provider-key",
        "data_dir": tmp_path,
        "upload_dir": tmp_path / "uploads",
        "outputs_dir": tmp_path / "outputs",
        "workspaces_dir": tmp_path / "workspaces",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_requires_a_dedicated_credential_encryption_key(tmp_path):
    settings = _production_settings(tmp_path)

    with pytest.raises(RuntimeError, match="JALORA_CREDENTIALS_ENCRYPTION_KEY"):
        validate_settings(settings)


@pytest.mark.parametrize("key", ["invalid-key", "not-a-fernet-key"])
def test_production_rejects_invalid_credential_encryption_key(tmp_path, key):
    settings = _production_settings(
        tmp_path,
        credentials_encryption_key=key,
    )

    with pytest.raises(RuntimeError, match="valid Fernet key"):
        validate_settings(settings)


def test_production_requires_credential_key_to_be_separate_from_jwt_key(tmp_path):
    key = Fernet.generate_key().decode("ascii")
    settings = _production_settings(
        tmp_path,
        jwt_secret=key,
        credentials_encryption_key=key,
    )

    with pytest.raises(RuntimeError, match="must be separate"):
        validate_settings(settings)


def test_production_accepts_valid_dedicated_credential_encryption_key(tmp_path):
    settings = _production_settings(
        tmp_path,
        credentials_encryption_key=Fernet.generate_key().decode("ascii"),
    )

    warnings = validate_settings(settings)
    assert isinstance(warnings, list)


def test_production_requires_redis(tmp_path):
    settings = _production_settings(
        tmp_path,
        credentials_encryption_key=Fernet.generate_key().decode("ascii"),
        redis_url=None,
    )
    with pytest.raises(RuntimeError, match="JALORA_REDIS_URL"):
        validate_settings(settings)


def test_production_frontend_base_must_match_exact_cors_origin(tmp_path):
    settings = _production_settings(
        tmp_path,
        credentials_encryption_key=Fernet.generate_key().decode("ascii"),
        frontend_base_url="https://another-app.vercel.app",
    )
    with pytest.raises(RuntimeError, match="included in JALORA_CORS_ORIGINS"):
        validate_settings(settings)


@pytest.mark.parametrize(
    "cors_origins",
    ["*", "https://*.vercel.app", "http://localhost:5173", "https://jalora.vercel.app/"],
)
def test_production_rejects_wildcard_or_non_https_cors(cors_origins, tmp_path):
    settings = _production_settings(
        tmp_path,
        credentials_encryption_key=Fernet.generate_key().decode("ascii"),
        cors_origins=cors_origins,
    )
    with pytest.raises(RuntimeError, match="exact public HTTPS origins"):
        validate_settings(settings)


def test_render_postgres_and_vercel_cors_urls_are_normalized(tmp_path):
    settings = _production_settings(
        tmp_path,
        database_url="postgres://user:pass@host.example:5432/jalora",
        cors_origins="https://jalora.vercel.app",
    )
    assert settings.normalized_database_url == (
        "postgresql+psycopg://user:pass@host.example:5432/jalora"
    )
    assert settings.database_dialect == "postgresql"
    assert settings.cors_origin_list == ["https://jalora.vercel.app"]


def test_production_rejects_sqlite_database(tmp_path):
    settings = _production_settings(
        tmp_path,
        database_url="sqlite:///data/jalora.db",
        credentials_encryption_key=Fernet.generate_key().decode("ascii"),
    )
    with pytest.raises(RuntimeError, match="SQLite"):
        validate_settings(settings)
