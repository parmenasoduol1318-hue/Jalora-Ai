"""Per-user provider key selection and disconnect settings.

Provider credentials stay encrypted, and disconnecting only affects the
current user's routing preference.
"""
from __future__ import annotations

from app.services.model_router import AUTO_PRIORITY
from app.services.provider_state import PROVIDER_NAMES


def _auth_headers(client, email: str = "who@test.com"):
    resp = client.post("/api/auth/register", json={
        "email": email, "password": "supersecret1", "name": "Who",
    })
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_provider_names_include_router_providers_and_workspace_agents():
    assert list(PROVIDER_NAMES[:-2]) == list(AUTO_PRIORITY)
    assert PROVIDER_NAMES[-2:] == ("copilot", "codex")
    assert "poolside" in PROVIDER_NAMES
    assert "nvidia" in PROVIDER_NAMES


def test_poolside_per_user_key_is_accepted_and_never_returned(client):
    headers = _auth_headers(client, "poolside-key@test.com")
    saved = client.post(
        "/api/settings/provider-key",
        headers=headers,
        json={"provider": "poolside", "api_key": "poolside-secret"},
    )
    assert saved.status_code == 200, saved.text
    assert "poolside-secret" not in saved.text
    assert saved.json()["provider"] == "poolside"

    settings = client.get("/api/settings", headers=headers)
    assert settings.status_code == 200
    assert "poolside" in settings.json()["provider_keys"]
    keys = client.get("/api/settings/provider-keys", headers=headers)
    assert keys.status_code == 200
    assert any(key["provider"] == "poolside" for key in keys.json())

    deleted = client.delete("/api/settings/provider-key/poolside", headers=headers)
    assert deleted.status_code == 200, deleted.text
    settings = client.get("/api/settings", headers=headers).json()
    assert "poolside" not in settings["provider_keys"]
    assert "poolside" in settings["disabled_providers"]


def test_nvidia_per_user_key_is_accepted_and_never_returned(client):
    headers = _auth_headers(client, "nvidia-key@test.com")
    saved = client.post(
        "/api/settings/provider-key",
        headers=headers,
        json={"provider": "nvidia", "api_key": "nvidia-secret"},
    )
    assert saved.status_code == 200, saved.text
    assert "nvidia-secret" not in saved.text
    assert saved.json()["provider"] == "nvidia"

    settings = client.get("/api/settings", headers=headers)
    assert settings.status_code == 200
    assert "nvidia" in settings.json()["provider_keys"]
    keys = client.get("/api/settings/provider-keys", headers=headers)
    assert keys.status_code == 200
    assert any(key["provider"] == "nvidia" for key in keys.json())

    deleted = client.delete("/api/settings/provider-key/nvidia", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert "nvidia" not in client.get(
        "/api/settings", headers=headers
    ).json()["provider_keys"]


def test_groq_key_choice_is_reported_and_enables_provider(client):
    headers = _auth_headers(client, "groq-key@test.com")
    client.patch(
        "/api/settings",
        headers=headers,
        json={"disabled_providers": ["groq"]},
    )
    saved = client.post(
        "/api/settings/provider-key",
        headers=headers,
        json={"provider": "groq", "api_key": "groq-user-secret"},
    )
    assert saved.status_code == 200, saved.text
    assert "groq-user-secret" not in saved.text

    providers = client.get("/api/providers", headers=headers).json()["providers"]
    assert providers["groq"]["jalora_key_configured"] is False
    assert providers["groq"]["user_key_configured"] is True
    assert providers["groq"]["configured"] is True
    assert providers["groq"]["disabled"] is False
    assert providers["groq"]["usable"] is True
    assert "groq-user-secret" not in str(providers)


def test_server_configured_key_is_available_as_a_distinct_source(client, monkeypatch):
    from app.api import system as system_api
    from app.api import settings as settings_api

    class SettingsWithGroqKey:
        @staticmethod
        def provider_status():
            return {"groq": {"model": "groq-test-model", "configured": True}}

    monkeypatch.setattr(system_api, "get_settings", lambda: SettingsWithGroqKey())
    monkeypatch.setattr(settings_api, "get_settings", lambda: SettingsWithGroqKey())
    headers = _auth_headers(client, "groq-shared-key@test.com")
    groq = client.get("/api/providers", headers=headers).json()["providers"]["groq"]
    assert groq["jalora_key_configured"] is True
    assert groq["user_key_configured"] is False
    assert groq["configured"] is True
    assert groq["usable"] is True

    saved = client.post(
        "/api/settings/provider-key",
        headers=headers,
        json={"provider": "groq", "api_key": "groq-personal-secret"},
    )
    assert saved.status_code == 200, saved.text
    deleted = client.delete("/api/settings/provider-key/groq", headers=headers)
    assert deleted.status_code == 200, deleted.text
    after_disconnect = client.get("/api/providers", headers=headers).json()["providers"]["groq"]
    assert after_disconnect["jalora_key_configured"] is True
    assert after_disconnect["user_key_configured"] is False
    assert after_disconnect["disabled"] is False
    assert after_disconnect["usable"] is True


def test_local_runtimes_are_reported_local_only_and_reject_api_keys(client):
    headers = _auth_headers(client, "local-provider@test.com")
    providers = client.get("/api/providers", headers=headers).json()["providers"]
    assert providers["ollama"]["local_only"] is True
    assert providers["lmstudio"]["local_only"] is True
    assert providers["jan"]["local_only"] is True
    assert providers["ollama"]["jalora_key_configured"] is False
    assert providers["lmstudio"]["jalora_key_configured"] is False

    for provider in ("ollama", "lmstudio"):
        response = client.post(
            "/api/settings/provider-key",
            headers=headers,
            json={"provider": provider, "api_key": "not-accepted"},
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "KEYLESS_PROVIDER"


def test_disconnected_ollama_memory_endpoint_does_not_probe(client, monkeypatch):
    headers = _auth_headers(client, "ollama-memory@test.com")

    def fail_if_called():
        raise AssertionError("disconnected Ollama memory monitor was accessed")

    monkeypatch.setattr("app.services.ollama_memory.get_monitor", fail_if_called)
    response = client.get("/api/ollama/memory", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"enabled": False, "connected": False}


def test_disconnect_reconnect_round_trip(client):
    headers = _auth_headers(client)
    resp = client.patch("/api/settings", headers=headers, json={
        "disabled_providers": ["groq", "openai"],
    })
    assert resp.status_code == 200, resp.text
    # Persisted in canonical routing-priority order, duplicates dropped.
    assert resp.json()["disabled_providers"] == ["groq", "openai"]

    providers = client.get("/api/providers", headers=headers).json()
    assert providers["disabled_providers"] == ["groq", "openai"]
    assert providers["providers"]["openai"]["disabled"] is True
    assert providers["providers"]["openai"]["usable"] is False
    assert providers["providers"]["groq"]["disabled"] is True
    assert providers["providers"]["ollama"]["disabled"] is False
    assert providers["providers"]["ollama"]["configured"] is False
    assert providers["providers"]["ollama"]["usable"] is False

    connected = client.patch("/api/settings", headers=headers, json={
        "ollama_enabled": True,
        "preferred_provider": "ollama",
        "model_name": "qwen2.5:7b",
    })
    assert connected.status_code == 200
    assert connected.json()["ollama_enabled"] is True
    assert connected.json()["preferred_provider"] == "ollama"
    enabled_status = client.get("/api/providers", headers=headers).json()["providers"]["ollama"]
    assert enabled_status["configured"] is True
    assert enabled_status["usable"] is True

    disconnected = client.patch(
        "/api/settings", headers=headers, json={"ollama_enabled": False},
    )
    assert disconnected.status_code == 200
    assert disconnected.json()["preferred_provider"] == "auto"
    assert disconnected.json()["model_name"] is None
    assert "ollama" in disconnected.json()["disabled_providers"]
    assert client.get("/api/providers", headers=headers).json()["providers"]["ollama"]["usable"] is False

    resp2 = client.patch("/api/settings", headers=headers, json={
        "disabled_providers": [],
    })
    assert resp2.status_code == 200
    assert resp2.json()["disabled_providers"] == []
    after = client.get("/api/providers", headers=headers).json()
    assert after["providers"]["openai"]["disabled"] is False
    assert after["providers"]["openai"]["usable"] is False  # no key in test env


def test_router_preferences_round_trip(client):
    headers = _auth_headers(client, "router-preferences@test.com")
    saved = client.patch("/api/settings", headers=headers, json={
        "preferred_provider": "openrouter",
        "model_name": "openrouter/free",
        "free_models_only": True,
        "manual_fallback": True,
    })

    assert saved.status_code == 200, saved.text
    assert saved.json()["preferred_provider"] == "openrouter"
    assert saved.json()["model_name"] == "openrouter/free"
    assert saved.json()["free_models_only"] is True
    assert saved.json()["manual_fallback"] is True

    cleared = client.patch("/api/settings", headers=headers, json={
        "model_name": None,
    })
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["model_name"] is None


def test_unknown_provider_rejected(client):
    headers = _auth_headers(client, "u2@test.com")
    resp = client.patch("/api/settings", headers=headers, json={
        "disabled_providers": ["wat"],
    })
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "UNKNOWN_PROVIDER"


def test_disabled_providers_are_per_user(client):
    a = _auth_headers(client, "a@test.com")
    b = _auth_headers(client, "b@test.com")
    client.patch("/api/settings", headers=a, json={"disabled_providers": ["openai"]})
    da = client.get("/api/providers", headers=a).json()
    db = client.get("/api/providers", headers=b).json()
    assert "openai" in da["disabled_providers"]
    assert da["providers"]["openai"]["disabled"] is True
    assert "openai" not in db["disabled_providers"]
    assert db["providers"]["openai"]["disabled"] is False