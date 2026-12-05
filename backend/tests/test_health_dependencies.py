from __future__ import annotations

import sys
from types import SimpleNamespace

from app.config import get_settings
from app.api import system


def test_health_returns_service_unavailable_when_configured_redis_is_down(
    client, monkeypatch
):
    class _UnavailableRedis:
        def ping(self):
            raise OSError("Redis unavailable")

    settings = get_settings().model_copy(
        update={"redis_url": "redis://unavailable:6379/0"}
    )
    monkeypatch.setattr(system, "get_settings", lambda: settings)
    monkeypatch.setitem(
        sys.modules,
        "redis",
        SimpleNamespace(
            Redis=SimpleNamespace(
                from_url=lambda *args, **kwargs: _UnavailableRedis()
            )
        ),
    )

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["capabilities"]["redis"] == "error: OSError"
