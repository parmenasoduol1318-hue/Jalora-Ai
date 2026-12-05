def test_register_login_me(client):
    reg = client.post("/api/auth/register", json={
        "email": "alice@example.com", "password": "longenough1", "name": "Alice",
    })
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    assert token

    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    login = client.post("/api/auth/login", json={
        "email": "alice@example.com", "password": "longenough1",
    })
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "alice@example.com"


def test_duplicate_email_conflicts(client):
    payload = {"email": "bob@example.com", "password": "longenough1", "name": "Bob"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    dup = client.post("/api/auth/register", json=payload)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_TAKEN"


def test_wrong_password_rejected(client):
    client.post("/api/auth/register", json={
        "email": "c@example.com", "password": "longenough1", "name": "C",
    })
    bad = client.post("/api/auth/login", json={
        "email": "c@example.com", "password": "wrongpassword",
    })
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_missing_token_rejected(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_refresh_without_cookie_returns_auth_error_not_validation_error(client):
    response = client.post("/api/auth/refresh", json={})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_chat_requires_auth(client):
    resp = client.post("/api/chat", json={"message": "hi"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] in ("NO_TOKEN", "TOKEN_INVALID", "UNAUTHORIZED")


def test_password_reset_is_generic_single_use_and_revokes_sessions(client):
    email = "password-reset@test.com"
    password = "OldPassword-2026"
    registered = client.post("/api/auth/register", json={
        "email": email,
        "password": password,
        "name": "Reset Test",
    })
    assert registered.status_code == 201

    unknown = client.post("/api/auth/forgot-password", json={"email": "unknown-reset@test.com"})
    assert unknown.status_code == 200
    assert "If an account exists" in unknown.json()["message"]

    requested = client.post("/api/auth/forgot-password", json={"email": email})
    assert requested.status_code == 200
    reset_token = requested.json().get("reset_token")
    assert reset_token

    reset = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": "NewPassword-2026",
    })
    assert reset.status_code == 200

    reused = client.post("/api/auth/reset-password", json={
        "token": reset_token,
        "new_password": "AnotherPassword-2026",
    })
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "RESET_TOKEN_INVALID"

    login_old = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_old.status_code == 401
    login_new = client.post("/api/auth/login", json={"email": email, "password": "NewPassword-2026"})
    assert login_new.status_code == 200
