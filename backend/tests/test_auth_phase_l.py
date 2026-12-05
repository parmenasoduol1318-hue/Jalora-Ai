"""Phase L auth hardening tests (§74): refresh tokens, logout, password change."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.auth.security import (
    create_refresh_token,
    hash_refresh_token,
    totp_code,
    verify_refresh_token,
)
from app.database.session import SessionLocal
from app.models.refresh_token import RefreshToken
from app.models.user import User


def test_totp_mfa_setup_login_and_disable(client):
    password = "longenough1"
    email = "totp-mfa@test.com"
    registered = client.post("/api/auth/register", json={
        "email": email,
        "password": password,
        "name": "MFA Test",
    })
    assert registered.status_code == 201
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}

    setup = client.post("/api/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = totp_code(secret)

    verified = client.post(
        "/api/auth/mfa/verify",
        headers=headers,
        json={"code": code},
    )
    assert verified.status_code == 200
    assert verified.json()["enabled"] is True

    missing = client.post("/api/auth/login", json={
        "email": email,
        "password": password,
    })
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "MFA_REQUIRED"

    valid = client.post("/api/auth/login", json={
        "email": email,
        "password": password,
        "mfa_code": totp_code(secret),
    })
    assert valid.status_code == 200

    disabled = client.post(
        "/api/auth/mfa/disable",
        headers={"Authorization": f"Bearer {valid.json()['access_token']}"},
        json={"current_password": password, "code": totp_code(secret)},
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False


def _register_and_login(client, email="phase_l@test.com", password="longenough1"):
    """Register a user, return (access_token, HttpOnly refresh cookie)."""
    # Fresh DB: ensure no prior user with same email.
    resp = client.post("/api/auth/register", json={
        "email": email,
        "password": password,
        "name": "Phase L Test",
    })
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], client.cookies.get("jalora_refresh")


def test_register_sets_httponly_refresh_cookie(client):
    response = client.post("/api/auth/register", json={
        "email": "rt1@test.com", "password": "longenough1", "name": "Phase L Test",
    })
    assert response.status_code == 201
    assert response.json()["access_token"].startswith("eyJ")
    assert response.json()["refresh_token"] is None
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/auth" in cookie
    refresh = client.cookies.get("jalora_refresh")
    assert refresh is not None
    assert len(refresh) > 16


def test_login_sets_httponly_refresh_cookie(client):
    access, refresh = _register_and_login(client, email="rt2@test.com")
    resp = client.post("/api/auth/login", json={
        "email": "rt2@test.com", "password": "longenough1",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["refresh_token"] is None
    assert client.cookies.get("jalora_refresh") != refresh


def test_refresh_issues_new_access_token(client):
    access, refresh = _register_and_login(client, email="rt3@test.com")
    resp = client.post("/api/auth/refresh", json={})
    assert resp.status_code == 200
    data = resp.json()
    new_access = data["access_token"]
    assert new_access  # issued a new access token
    assert data["refresh_token"] is None
    assert client.cookies.get("jalora_refresh") != refresh
    assert client.post(
        "/api/auth/refresh",
        json={"refresh_token": refresh},
    ).status_code == 401
    rotated_refresh = client.cookies.get("jalora_refresh")
    assert rotated_refresh
    assert client.post(
        "/api/auth/refresh",
        json={"refresh_token": rotated_refresh},
    ).status_code == 200
    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    ).status_code == 200


def test_refresh_rejects_invalid_token(client):
    resp = client.post("/api/auth/refresh", json={"refresh_token": "garbage-token-xyz"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_INVALID"


def test_logout_revokes_refresh_token(client):
    access, refresh = _register_and_login(client, email="rt4@test.com")
    resp = client.post("/api/auth/logout", json={})
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert client.cookies.get("jalora_refresh") is None
    resp2 = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert resp2.status_code == 401
    assert resp2.json()["error"]["code"] == "TOKEN_INVALID"
    access_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert access_response.status_code == 401
    assert access_response.json()["error"]["code"] == "SESSION_REVOKED"
    asset_response = client.get(f"/api/creative/files/missing?token={access}")
    assert asset_response.status_code == 401
    assert asset_response.json()["error"]["code"] == "SESSION_REVOKED"


def test_logout_revokes_only_the_current_session(client):
    access1, _ = _register_and_login(client, email="multi-session@test.com")
    access2 = client.post("/api/auth/login", json={
        "email": "multi-session@test.com",
        "password": "longenough1",
    }).json()["access_token"]

    logout_response = client.post("/api/auth/logout", json={})

    assert logout_response.status_code == 200
    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access2}"},
    ).status_code == 401
    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access1}"},
    ).status_code == 200


def test_logout_unknown_token_still_returns_ok(client):
    """Logout with a never-issued token is a no-op success (§74)."""
    resp = client.post("/api/auth/logout", json={"refresh_token": "does-not-exist-123"})
    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_change_password_revokes_all_refresh_tokens(client):
    access, refresh = _register_and_login(client, email="rt5@test.com")
    headers = {"Authorization": f"Bearer {access}"}
    ref_resp = client.post("/api/auth/refresh", json={})
    assert ref_resp.status_code == 200
    refresh2 = client.cookies.get("jalora_refresh")
    assert refresh2 and refresh2 != refresh
    second_login = client.post("/api/auth/login", json={
        "email": "rt5@test.com",
        "password": "longenough1",
    })
    assert second_login.status_code == 200
    access2 = second_login.json()["access_token"]
    refresh3 = client.cookies.get("jalora_refresh")
    # Change password — this should revoke both refresh tokens.
    resp = client.post("/api/auth/change-password", json={
        "current_password": "longenough1",
        "new_password": "newpassword1",
    }, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert client.cookies.get("jalora_refresh") is None
    # Both old refresh tokens should now be invalid.
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh2}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh3}).status_code == 401
    # Password changes revoke access as well as refresh tokens.
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access2}"},
    ).status_code == 401
    resp_old_pw = client.post("/api/auth/login", json={
        "email": "rt5@test.com", "password": "longenough1",
    })
    assert resp_old_pw.status_code == 401
    resp_new_pw = client.post("/api/auth/login", json={
        "email": "rt5@test.com", "password": "newpassword1",
    })
    assert resp_new_pw.status_code == 200


def test_account_export_is_owner_scoped_and_downloadable(client):
    access_a, _ = _register_and_login(client, email="export-a@test.com")
    from app.models.credential import Credential
    from app.services.credential_store import fernet_encrypt

    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == "export-a@test.com"))
        db.add(Credential(
            user_id=owner.id,
            domain="example.com",
            username="private-user",
            secret=fernet_encrypt("private-secret-material"),
        ))
        db.commit()
    client.post(
        "/api/conversations",
        json={"title": "A private conversation"},
        headers={"Authorization": f"Bearer {access_a}"},
    )
    access_b, _ = _register_and_login(client, email="export-b@test.com")
    response_b = client.get(
        "/api/auth/export",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert response_b.status_code == 200
    assert "attachment" in response_b.headers["content-disposition"]
    payload = response_b.json()
    assert payload["format"] == "jalora-account-export-v1"
    assert payload["account"]["email"] == "export-b@test.com"
    assert "A private conversation" not in str(payload)

    response_a = client.get(
        "/api/auth/export",
        headers={"Authorization": f"Bearer {access_a}"},
    )
    export_text = response_a.text
    assert response_a.status_code == 200
    assert "private-secret-material" not in export_text
    assert "gAAAA" not in export_text
    exported_credentials = response_a.json()["records"]["user_credentials"]
    assert exported_credentials[0]["secret"] == "***redacted***"


def test_account_delete_requires_password_and_removes_owned_data(client):
    access, _ = _register_and_login(client, email="delete-me@test.com")
    headers = {"Authorization": f"Bearer {access}"}
    with SessionLocal() as db:
        deleted_user = db.scalar(
            select(User).where(User.email == "delete-me@test.com")
        )
        deleted_user_id = deleted_user.id
    from app.config import get_settings

    settings = get_settings()
    owned_upload = settings.upload_dir / deleted_user_id
    owned_output = settings.outputs_dir / deleted_user_id
    owned_workspace = settings.workspaces_dir / deleted_user_id
    owned_upload.mkdir(parents=True, exist_ok=True)
    owned_output.mkdir(parents=True, exist_ok=True)
    owned_workspace.mkdir(parents=True, exist_ok=True)
    for root in (owned_upload, owned_output, owned_workspace):
        (root / "owned-file.txt").write_text("private", encoding="utf-8")

    unrelated_upload = settings.upload_dir / "unrelated-user"
    unrelated_upload.mkdir(parents=True, exist_ok=True)
    unrelated_file = unrelated_upload / "keep.txt"
    unrelated_file.write_text("keep", encoding="utf-8")

    conversation = client.post(
        "/api/conversations",
        json={"title": "Delete this conversation"},
        headers=headers,
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["id"]

    wrong = client.post(
        "/api/auth/delete-account",
        json={"current_password": "wrong-password"},
        headers=headers,
    )
    assert wrong.status_code == 401
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    deleted = client.post(
        "/api/auth/delete-account",
        json={"current_password": "longenough1"},
        headers=headers,
    )
    assert deleted.status_code == 200
    assert deleted.json()["success"] is True
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get(
        f"/api/conversations/{conversation_id}",
        headers=headers,
    ).status_code in (401, 404)
    assert not owned_upload.exists()
    assert not owned_output.exists()
    assert not owned_workspace.exists()
    assert unrelated_file.read_text(encoding="utf-8") == "keep"
    unrelated_file.unlink()
    unrelated_upload.rmdir()


def test_change_password_rejects_wrong_current(client):
    access, refresh = _register_and_login(client, email="rt6@test.com")
    headers = {"Authorization": f"Bearer {access}"}
    resp = client.post("/api/auth/change-password", json={
        "current_password": "wrongpassword",
        "new_password": "newpassword1",
    }, headers=headers)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_refresh_token_hash_is_stored_not_raw():
    """The raw refresh token must never be persisted — only its SHA-256 hash."""
    raw = create_refresh_token("user-123")
    hashed = hash_refresh_token(raw)
    assert raw != hashed
    assert verify_refresh_token(raw, hashed) is True
    assert verify_refresh_token("wrong", hashed) is False


def test_refresh_token_expiry():
    """An expired refresh token should be detected."""
    # We can't easily create an expired token through the API, so test the model.
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "nonexistent-phase-l@test.com"))
        if user is None:
            user = User(
                email="nonexistent-phase-l@test.com",
                name="Test",
                password_hash="x",
                prefs={},
            )
            db.add(user)
            db.commit()
        token = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token("test-token"),
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),  # expired
        )
        db.add(token)
        db.commit()
        assert token.is_expired() is True
