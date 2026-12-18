"""Model router selection: override, pinning, complexity, vision (spec §4)."""
from __future__ import annotations

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.config import Settings
from app.errors import (
    BadRequestError,
    ModelNotConfiguredError,
    ServiceUnavailableError,
)
from app.services import model_router as mr
from app.services import ollama_memory, provider_extensions, provider_health
from app.services.model_router import ModelRouter, estimate_complexity

_PROVIDER_KEY_ENV = (
    "JALORA_OPENAI_API_KEY", "JALORA_ANTHROPIC_API_KEY", "JALORA_GOOGLE_API_KEY",
    "JALORA_GROQ_API_KEY", "JALORA_DEEPSEEK_API_KEY", "JALORA_MISTRAL_API_KEY",
    "JALORA_OPENROUTER_API_KEY", "JALORA_TAVILY_API_KEY", "JALORA_DEFAULT_PROVIDER",
    "JALORA_POOLSIDE_API_KEY", "JALORA_CEREBRAS_API_KEY", "JALORA_NVIDIA_API_KEY",
    "JALORA_COHERE_API_KEY", "JALORA_PERPLEXITY_API_KEY",
)

# ``app.services.provider_extensions`` (imported via ``app.main`` in conftest)
# appends local alternatives after the preferred cloud providers, with Ollama
# preceding LM Studio and Jan as the first keyless runtime.
LOCAL_FALLBACK = "ollama"
LOCAL_KEYLESS = ("lmstudio", "jan", "ollama")


@pytest.fixture(autouse=True)
def _clean_provider_env(monkeypatch):
    """Tests must not see keys from the developer's shell or jalora/.env."""
    provider_health.reset()
    monkeypatch.setattr(ModelRouter, "_local_runtime_reachable", lambda _self, _name: True)
    monkeypatch.setattr(provider_extensions, "_loaded_lmstudio_models", lambda _spec: [])
    for name in _PROVIDER_KEY_ENV:
        monkeypatch.delenv(name, raising=False)
    yield
    provider_health.reset()


def _settings(**overrides) -> Settings:
    base: dict = {name.removeprefix("JALORA_").lower(): None
                  for name in _PROVIDER_KEY_ENV
                  if name != "JALORA_DEFAULT_PROVIDER"}
    base["default_provider"] = "auto"
    base["local_provider_preference"] = LOCAL_FALLBACK
    base["ollama_enabled"] = True
    base.update(overrides)
    return Settings(_env_file=None, **base)


# ---------------------------------------------------------------------------


def test_unknown_provider_override_rejected():
    router = ModelRouter(_settings())
    with pytest.raises(BadRequestError):
        router.route(provider_override="nope")


def test_ollama_is_disconnected_by_default_and_not_probed(monkeypatch):
    probes = []

    def record_probe(_router, name):
        probes.append(name)
        return True

    monkeypatch.setattr(ModelRouter, "_local_runtime_reachable", record_probe)
    router = ModelRouter(Settings(_env_file=None))

    assert router.is_configured("ollama") is False
    assert all(route.provider.name != "ollama" for route in router.route_chain())
    assert "ollama" not in probes


def test_user_must_explicitly_connect_ollama_before_it_can_route():
    router = ModelRouter(_settings(ollama_enabled=False))
    provider_extensions.set_active_user_providers({"ollama"})
    try:
        routes = router.route_chain()
    finally:
        provider_extensions.set_active_user_providers(set())

    assert any(route.provider.name == "ollama" for route in routes)


def test_personal_provider_key_makes_cloud_provider_routable():
    router = ModelRouter(_settings())
    provider_extensions.set_active_user_keys(frozenset({"openai"}))
    provider_extensions.set_active_user_key_values(
        {"openai": "test-personal-key"},
    )
    try:
        route = router.route(provider_override="openai")
        route = provider_extensions.apply_user_key_to_route(route)
    finally:
        provider_extensions.clear_active_user_keys()

    assert route.provider.name == "openai"
    assert route.provider.api_key == "test-personal-key"


def test_unconfigured_provider_override_falls_back():
    # A soft preference for a provider that is not configured must not fail
    # the turn: route silently to the next available provider (local, keyless).
    router = ModelRouter(_settings())
    route = router.route(provider_override="openai")
    assert route.provider.name == LOCAL_FALLBACK


def test_provider_override_selects_spec():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    route = router.route(provider_override="openai")
    assert route.provider.name == "openai"
    assert route.reason == "user override"


def test_poolside_provider_uses_official_openai_compatible_endpoint():
    router = ModelRouter(_settings(poolside_api_key="poolside-test-key"))
    route = router.route(provider_override="poolside")
    assert route.provider.name == "poolside"
    assert route.provider.base_url == "https://inference.poolside.ai/v1"
    assert route.provider.api_key == "poolside-test-key"
    assert route.model == "laguna-s-2.1"


def test_requested_openai_compatible_providers_use_configured_models():
    settings = _settings(
        google_api_key="google-test",
        google_model="gemini-3.5-flash-lite",
        groq_api_key="groq-test",
        groq_model="openai/gpt-oss-20b",
        cohere_api_key="cohere-test",
        cerebras_api_key="cerebras-test",
        cerebras_model="qwen-3.8-27b",
        openrouter_api_key="openrouter-test",
        openrouter_model="openrouter/free",
        nvidia_api_key="nvidia-test",
        nvidia_model="nvidia/nemotron-3.5-lightning-30b-a3b",
        mistral_api_key="mistral-test",
        mistral_model="mistral-small-latest",
    )
    router = ModelRouter(settings)
    expected = {
        "google": ("https://generativelanguage.googleapis.com/v1beta/openai",
                   "gemini-3.5-flash-lite", "google-test"),
        "groq": ("https://api.groq.com/openai/v1",
                 "openai/gpt-oss-20b", "groq-test"),
        "cohere": ("https://api.cohere.com/compatibility/v1",
                   "command-r-plus", "cohere-test"),
        "cerebras": ("https://api.cerebras.ai/v1",
                     "qwen-3.8-27b", "cerebras-test"),
        "openrouter": ("https://openrouter.ai/api/v1",
                       "openrouter/free", "openrouter-test"),
        "nvidia": ("https://integrate.api.nvidia.com/v1",
                   "nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia-test"),
        "mistral": ("https://api.mistral.ai/v1",
                    "mistral-small-latest", "mistral-test"),
    }

    for provider, (base_url, model, api_key) in expected.items():
        route = router.route(provider_override=provider)
        assert route.provider.base_url == base_url
        assert route.model == model
        assert route.provider.api_key == api_key


def test_pinned_default_provider_wins():
    router = ModelRouter(_settings(default_provider="groq", groq_api_key="gsk-test"))
    route = router.route(message="hello")
    assert route.provider.name == "groq"
    assert route.reason == "configured default provider"


def test_pinned_default_provider_unconfigured_falls_back():
    # A pinned default that is not configured is a soft hint: auto-routing
    # takes over (local providers are keyless), so open-source-only setups work.
    router = ModelRouter(_settings(default_provider="groq"))
    route = router.route(message="hello")
    assert route.provider.name == LOCAL_FALLBACK


def test_auto_picks_first_configured_by_priority():
    router = ModelRouter(_settings(
        groq_api_key="gsk-x",
        google_api_key="g-x",
        cerebras_api_key="c-x",
    ))
    route = router.route(message="hello")
    assert route.provider.name == "groq"
    assert route.reason.startswith("auto (simple, text)")


def test_complexity_uses_strong_model():
    router = ModelRouter(_settings(openai_api_key="sk-x"))
    disabled = ["groq", "google", "cerebras", "nvidia", "mistral", "openrouter", "ollama"]
    simple = router.route(message="hi", disabled=disabled)
    complex_ = router.route(
        message="research and compare architectures step by step",
        disabled=disabled,
    )
    assert simple.model == "gpt-4o-mini"
    assert complex_.model == "gpt-4o"


def test_auto_falls_back_to_local_when_no_keys():
    # Local providers are keyless, so auto routing still works honestly offline.
    router = ModelRouter(_settings())
    route = router.route(message="hello")
    assert route.provider.name == LOCAL_FALLBACK


def test_cloud_provider_is_tried_before_local_preference():
    router = ModelRouter(_settings(
        openai_api_key="sk-test",
        local_provider_preference="ollama",
    ))

    route = router.route(message="hello")
    chain = router.route_chain(message="hello")
    names = [candidate.provider.name for candidate in chain]
    first_local = next(
        index for index, name in enumerate(names) if name in LOCAL_KEYLESS
    )

    assert route.provider.name == "openai"
    assert chain[0].provider.name == "openai"
    assert names[:first_local] == ["openai"]


def test_remote_jan_endpoint_is_not_treated_as_local_fallback():
    router = ModelRouter(_settings(
        jan_base_url="https://jan.example.com/v1",
    ))

    route = router.route(provider_override="jan")

    assert route.provider.name == "jan"
    assert not router._is_local_fallback("jan")


def test_observed_provider_latency_improves_cloud_selection():
    provider_health.record_success("openai", "gpt-4o-mini", duration_ms=900)
    provider_health.record_success("groq", "openai/gpt-oss-120b", duration_ms=120)
    router = ModelRouter(_settings(
        openai_api_key="sk-test",
        groq_api_key="gsk-test",
    ))

    assert router.route(message="hello").provider.name == "groq"


def test_unreachable_local_fallback_reports_provider_unavailable(monkeypatch):
    monkeypatch.setattr(ModelRouter, "_local_runtime_reachable", lambda _self, _name: False)
    router = ModelRouter(_settings())

    with pytest.raises(ServiceUnavailableError) as error:
        router.route(message="hello")

    assert error.value.code == "PROVIDER_UNAVAILABLE"
    assert router.route_chain(message="hello") == []


# --- per-user disconnect (provider disabled) -------------------------------


def test_disabled_provider_skipped_in_auto():
    router = ModelRouter(_settings(groq_api_key="gsk-x", google_api_key="g-x"))
    route = router.route(message="hello", disabled=["groq"])
    assert route.provider.name == "google"


def test_disabled_provider_override_falls_back():
    # Even an explicit override is a soft hint when the user has disconnected
    # the provider: fall through to auto-routing instead of erroring.
    router = ModelRouter(_settings(openai_api_key="sk-x"))
    route = router.route(provider_override="openai", disabled=["openai"])
    assert route.provider.name == LOCAL_FALLBACK


def test_pinned_default_provider_disabled_skipped():
    router = ModelRouter(_settings(default_provider="groq", groq_api_key="gsk-test"),
                         )
    route = router.route(message="hello", disabled=["groq"])
    assert route.provider.name == LOCAL_FALLBACK


def test_all_providers_disabled_raises():
    router = ModelRouter(_settings())
    with pytest.raises(ModelNotConfiguredError):
        router.route(message="hello", disabled=list(LOCAL_KEYLESS))


# --- request headers (no empty Authorization for keyless providers) ---------


def test_ollama_model_sends_no_auth_header():
    router = ModelRouter(_settings())
    model = router.get_model(router.route(provider_override="ollama"))
    assert model.spec.name == "ollama"
    assert model.spec.api_style == "ollama"
    assert model.spec.base_url == "http://localhost:11434"
    headers = model._headers
    assert "Authorization" not in headers
    assert all(headers.values())  # no empty header values


def test_keyed_provider_sends_bearer_header():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    model = router.get_model(router.route(provider_override="openai"))
    assert model._headers["Authorization"] == "Bearer sk-test"


def test_openrouter_sends_identifying_headers():
    router = ModelRouter(_settings(openrouter_api_key="or-test"))
    model = router.get_model(router.route(provider_override="openrouter"))
    assert model._headers["HTTP-Referer"] == "https://jalora.local"
    assert model._headers["X-Title"] == "Jalora"


def test_free_only_routing_excludes_paid_models_and_providers():
    router = ModelRouter(_settings(
        free_models_only=True,
        openai_api_key="sk-test",
        openrouter_api_key="or-test",
        openrouter_model="provider/paid-model",
        openrouter_fallback_models="provider/free-model:free",
    ))

    routes = router.route_chain(message="hello")

    assert routes
    assert all(
        route.provider.name in {"openrouter", "ollama", "lmstudio", "jan"}
        for route in routes
    )
    assert all(
        route.provider.name != "openrouter" or route.model.endswith(":free")
        for route in routes
    )
    assert not any(route.provider.name == "openai" for route in routes)


def test_per_user_free_only_selects_a_configured_free_openrouter_alternate():
    router = ModelRouter(_settings(
        openai_api_key="sk-test",
        openrouter_api_key="or-test",
        openrouter_model="provider/paid-model",
        openrouter_fallback_models="provider/free-model:free",
    ))
    route = router.route(message="hello", free_models_only=True)

    assert route.provider.name == "openrouter"
    assert route.model == "provider/free-model:free"


def test_provider_health_cooldown_is_model_scoped_for_rate_limits():
    from app.services import provider_health

    provider_health.reset()
    error = provider_health.ProviderRequestError("groq", 429, "30")
    provider_health.record_failure("groq", "model-a", error, now=100)

    assert provider_health.is_cooling_down("groq", "model-a", now=101)
    assert not provider_health.is_cooling_down("groq", "model-b", now=101)
    assert provider_health.is_retryable_provider_error(
        provider_health.ProviderRequestError(
            "openrouter", 402, model="provider/model:free"
        )
    )
    assert provider_health.is_retryable_provider_error(
        provider_health.ProviderRequestError(
            "openrouter", 402, model="provider/paid-model"
        )
    )
    assert provider_health.is_retryable_provider_error(
        provider_health.ProviderRequestError("groq", 401, model="model-a")
    )


def test_credit_exhaustion_cools_the_provider_and_routes_to_another():
    router = ModelRouter(_settings(openai_api_key="sk-test", groq_api_key="gsk-test"))
    error = provider_health.ProviderRequestError(
        "openai", 402, model="gpt-4o-mini",
    )

    assert provider_health.is_retryable_provider_error(error)
    provider_health.record_failure("openai", "gpt-4o-mini", error)
    assert provider_health.is_cooling_down("openai", "gpt-4o")

    routes = router.route_chain(
        message="hello",
        provider_override="openai",
    )
    providers = {route.provider.name for route in routes}
    assert "openai" not in providers
    assert "groq" in providers


def test_429_credit_exhaustion_cools_all_models_for_provider():
    router = ModelRouter(_settings(openai_api_key="sk-test", groq_api_key="gsk-test"))
    error = router.get_model(mr.TaskRoute(
        router.specs["openai"], "gpt-4o-mini", "test",
    ))._provider_error(429, body='{"error":{"code":"insufficient_quota"}}')

    assert error.failure_kind == "quota_exhausted"
    assert provider_health.is_cooling_down("openai", "gpt-4o")
    assert provider_health.is_cooling_down("openai", "gpt-4o-mini")


def test_missing_cloud_model_is_retryable_and_uses_another_cloud_provider():
    router = ModelRouter(_settings(
        openai_api_key="sk-test",
        groq_api_key="gsk-test",
    ))
    model_name = router.specs["openai"].default_model
    error = router.get_model(mr.TaskRoute(
        router.specs["openai"], model_name, "test",
    ))._provider_error(404, body='{"error":{"message":"model not found"}}')

    assert error.failure_kind == "model_unavailable"
    assert provider_health.is_retryable_provider_error(error)
    routes = router.route_chain(
        message="hello",
        provider_override="openai",
    )
    providers = {route.provider.name for route in routes}
    assert "openai" not in providers
    assert "groq" in providers


def test_cohere_compatibility_endpoint_and_method_not_allowed_failover():
    router = ModelRouter(_settings(cohere_api_key="cohere-test"))
    cohere = router.specs["cohere"]
    assert cohere.base_url == "https://api.cohere.com/compatibility/v1"

    error = router.get_model(mr.TaskRoute(
        cohere, cohere.default_model, "test",
    ))._provider_error(405)
    assert provider_health.is_retryable_provider_error(error)
    assert provider_health.is_cooling_down("cohere", cohere.default_model)
    routes = router.route_chain(message="hello", provider_override="cohere")
    assert "cohere" not in {route.provider.name for route in routes}


def test_google_resource_exhaustion_skips_provider_and_routes_to_another():
    router = ModelRouter(_settings(
        google_api_key="google-test",
        openai_api_key="sk-test",
    ))
    error = router.get_model(mr.TaskRoute(
        router.specs["google"], router.specs["google"].default_model, "test",
    ))._provider_error(
        429,
        body=json.dumps({
            "error": {
                "status": "RESOURCE_EXHAUSTED",
                "message": "Resource exhausted: daily request quota reached.",
            },
        }),
    )

    assert error.failure_kind == "quota_exhausted"
    assert provider_health.is_cooling_down("google", router.specs["google"].default_model)
    routes = router.route_chain(message="hello", provider_override="google")
    assert "google" not in {route.provider.name for route in routes}
    assert "openai" in {route.provider.name for route in routes}


def test_transient_429_remains_model_scoped_rate_limit():
    assert mr._classify_provider_failure(
        429, '{"error":{"status":"RATE_LIMIT_EXCEEDED","message":"Too many requests"}}'
    ) == "rate_limit"


def test_incomplete_provider_stream_is_retryable_and_model_scoped():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    model_name = router.specs["openai"].default_model
    error = router.get_model(mr.TaskRoute(
        router.specs["openai"], model_name, "test",
    ))._provider_error(502, body="Incomplete provider stream: missing completion marker.")

    assert error.failure_kind == "incomplete_stream"
    assert provider_health.is_retryable_provider_error(error)
    provider_health.record_failure("openai", model_name, error)
    assert provider_health.is_cooling_down("openai", model_name)
    assert not provider_health.is_cooling_down(
        "openai", router.specs["openai"].strong_model,
    )


def test_context_window_failure_is_model_scoped_and_fallback_eligible():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    model = router.specs["openai"].default_model
    error = router.get_model(mr.TaskRoute(
        router.specs["openai"], model, "test",
    ))._provider_error(400, body="maximum context length exceeded")

    assert error.failure_kind == "context_window"
    assert provider_health.is_retryable_provider_error(error)
    provider_health.record_failure("openai", model, error)
    assert provider_health.is_cooling_down("openai", model)
    assert not provider_health.is_cooling_down(
        "openai", router.specs["openai"].strong_model,
    )


def test_payload_too_large_is_model_scoped_and_fallback_eligible():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    model = router.specs["openai"].default_model
    error = router.get_model(mr.TaskRoute(
        router.specs["openai"], model, "test",
    ))._provider_error(413, body="Request Entity Too Large")

    assert error.failure_kind == "context_window"
    assert provider_health.is_retryable_provider_error(error)
    provider_health.record_failure("openai", model, error)
    assert provider_health.is_cooling_down("openai", model)
    assert not provider_health.is_cooling_down(
        "openai", router.specs["openai"].strong_model,
    )


# --- vision routing (modality="image") -------------------------------------


def test_image_keeps_vision_capable_chosen_provider():
    router = ModelRouter(_settings(openai_api_key="sk-x"))
    route = router.route(
        message="describe", modality="image", provider_override="openai"
    )
    assert route.provider.name == "openai"


def test_image_keeps_google_when_google_is_the_route():
    router = ModelRouter(_settings(google_api_key="g-x"))
    route = router.route(message="describe", modality="image")
    assert route.provider.name == "google"


def test_image_switches_to_vision_capable_provider():
    # Groq is preferred for text but has no vision; only local ollama remains.
    router = ModelRouter(_settings(groq_api_key="gsk-x"))
    text = router.route(message="hello")
    assert text.provider.name == "groq"
    image = router.route(message="describe", modality="image")
    assert image.provider.name == "ollama"


def test_image_respects_private_routing():
    # Privacy preference must not be silently broken by vision routing.
    router = ModelRouter(_settings(openai_api_key="sk-x"))
    route = router.route(message="describe", prefer_private=True, modality="image")
    assert route.provider.name == "ollama"


def test_local_only_routing_ignores_cloud_default_and_never_uses_cloud(monkeypatch):
    monkeypatch.setattr(
        provider_extensions, "_loaded_lmstudio_models", lambda _spec: [],
    )
    router = ModelRouter(_settings(
        default_provider="openai",
        openai_api_key="sk-test",
    ))

    route = router.route(require_private=True)
    chain = router.route_chain(require_private=True)

    assert route.provider.name == "ollama"
    assert route.reason.startswith("local-only")
    assert chain
    assert all(
        router._is_loopback_local_provider(candidate.provider.name)
        for candidate in chain
    )


def test_local_only_routing_rejects_explicit_cloud_override():
    router = ModelRouter(_settings(openai_api_key="sk-test"))

    with pytest.raises(BadRequestError) as error:
        router.route(require_private=True, provider_override="openai")

    assert error.value.code == "LOCAL_ONLY_PROVIDER_REQUIRED"


def test_local_only_routing_rejects_non_loopback_local_endpoint():
    router = ModelRouter(_settings(
        ollama_base_url="https://models.example.com",
        lmstudio_base_url="https://studio.example.com/v1",
        jan_base_url="https://jan.example.com/v1",
    ))

    with pytest.raises(ServiceUnavailableError) as error:
        router.route(require_private=True)

    assert error.value.code == "LOCAL_MODEL_UNAVAILABLE"


def test_local_only_route_chain_fails_closed_when_local_provider_disabled():
    router = ModelRouter(_settings(openai_api_key="sk-test"))

    with pytest.raises(ServiceUnavailableError) as error:
        router.route_chain(
            require_private=True,
            disabled=["ollama", "lmstudio", "jan"],
        )

    assert error.value.code == "LOCAL_MODEL_UNAVAILABLE"


def test_cloud_healthcheck_does_not_claim_live_availability():
    router = ModelRouter(_settings(openai_api_key="sk-test"))
    result = asyncio.run(router.healthcheck("openai"))

    assert result["available"] is None
    assert result["live_probe"] is False
    assert "live generation probe not performed" in result["detail"]


def test_loopback_model_requests_bypass_proxy_environment(monkeypatch):
    local_client = object()
    cloud_client = object()
    monkeypatch.setattr(mr, "get_local_async_client", lambda: local_client)
    monkeypatch.setattr(mr, "get_async_client", lambda: cloud_client)
    local_model = mr.JaloraChatModel(
        spec=mr.ProviderSpec(
            "ollama", "ollama", "http://127.0.0.1:11434", None,
            "local-model", "local-model", requires_key=False,
        ),
    )
    remote_model = mr.JaloraChatModel(
        spec=mr.ProviderSpec(
            "openai", "openai", "https://api.example.com/v1", "key",
            "remote-model", "remote-model",
        ),
    )

    assert local_model._request_async_client() is local_client
    assert remote_model._request_async_client() is cloud_client


# ---------------------------------------------------------------------------


def test_estimate_complexity_markers_and_length():
    assert estimate_complexity("hello there") == "simple"
    assert estimate_complexity("please research and compare the options") == "complex"
    assert estimate_complexity("x" * 601) == "complex"


# --- memory-safe Ollama fallback -------------------------------------------


def _ollama_model(model: str = "qwen2.5:1.5b") -> mr.JaloraChatModel:
    spec = mr.ProviderSpec(
        "ollama", "ollama", "http://ollama", None,
        "qwen2.5:7b", "qwen2.5:7b", requires_key=False,
    )
    return mr.JaloraChatModel(spec=spec, model_name=model)


def _default_ladder(monkeypatch):
    monkeypatch.setattr(
        ollama_memory, "model_tiers",
        lambda: ["qwen2.5:7b", "qwen2.5:1.5b", "qwen2.5:0.5b"],
    )


def test_attempt_models_non_ollama_single():
    spec = mr.ProviderSpec(
        "openai", "openai", "https://api.openai.com/v1", "sk-x",
        "gpt-4o-mini", "gpt-4o",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="gpt-4o-mini")
    assert model._ollama_attempt_models("gpt-4o-mini") == ["gpt-4o-mini"]


def test_shared_http_clients_are_singletons():
    """Connection pools are reused: exactly one async + one sync client
    per process instead of a fresh instance per model call."""
    mr.reset_http_clients()
    try:
        a = mr.get_async_client()
        b = mr.get_async_client()
        assert a is b
        s1 = mr.get_sync_client()
        s2 = mr.get_sync_client()
        assert s1 is s2
        assert a is not s1
    finally:
        mr.reset_http_clients()


def test_attempt_models_ollama_starts_at_current_tier(monkeypatch):
    _default_ladder(monkeypatch)
    assert _ollama_model("qwen2.5:1.5b")._ollama_attempt_models("qwen2.5:1.5b") == [
        "qwen2.5:1.5b", "qwen2.5:0.5b",  # not the whole ladder: no going "up"
    ]


def test_attempt_models_custom_ollama_gets_no_fallback():
    model = _ollama_model("custom:tiny")
    assert model._ollama_attempt_models("custom:tiny") == ["custom:tiny"]


def test_retryable_ollama_markers():
    model = _ollama_model()
    assert model._retryable_ollama('{"error":"out-of-memory"}') is True
    assert model._retryable_ollama(
        "ggml_backend_cpu_buffer_type_alloc_buffer: failed to allocate buffer"
    ) is True
    assert model._retryable_ollama("std::bad_alloc") is True
    assert model._retryable_ollama('{"error":"model qwen2.5:7b not found"}') is True
    assert model._retryable_ollama('{"error":"bad request"}') is False


def test_retryable_ollama_never_for_cloud():
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    assert model._retryable_ollama('{"error":"out-of-memory"}') is False
    assert model._retryable_ollama('{"error":"model not found"}') is False


class _FakeStream:
    def __init__(self, status_code, lines=(), body="", json_data=None):
        self.status_code = status_code
        self.headers = {}
        self._lines = list(lines)
        self._body = body
        self._json_data = json_data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def aread(self):
        return self._body.encode()

    def aiter_lines(self):
        async def _it():
            for line in self._lines:
                yield line
        return _it()

    @property
    def text(self):
        return self._body

    def json(self):
        return self._json_data or {}


class _FakeStreamClient:
    """Scripted httpx client: one response per stream()/post() call."""

    def __init__(self, *responses):
        self._queue = list(responses)
        self.calls: list[tuple[str, str, dict | None]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def stream(self, method, url, headers=None, json=None, timeout=None):
        self.calls.append((method, url, dict(json) if json is not None else None))
        return self._queue.pop(0)

    async def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append(("POST", url, dict(json) if json is not None else None))
        return self._queue.pop(0)


async def _collect_text(gen):
    parts = []
    async for chunk in gen:
        parts.append(chunk.message.content or "")
    return "".join(parts)


def test_adjacent_json_tool_arguments_expand_into_distinct_calls():
    raw_arguments = '{"query":"Transparency International Kenya"}{"query":"Code for Africa"}'

    calls = mr._parse_tool_calls([{
        "id": "call-contacts",
        "function": {"name": "search_web", "arguments": raw_arguments},
    }])

    assert [call["args"] for call in calls] == [
        {"query": "Transparency International Kenya"},
        {"query": "Code for Africa"},
    ]
    assert [call["id"] for call in calls] == [
        "call-contacts_part_1",
        "call-contacts_part_2",
    ]


def test_invalid_tool_arguments_remain_explicitly_invalid():
    raw_arguments = '{"query":"Transparency International Kenya"}{"query":'

    calls = mr._parse_tool_calls([{
        "id": "call-invalid",
        "function": {"name": "search_web", "arguments": raw_arguments},
    }])

    assert len(calls) == 1
    assert calls[0]["args"] == {"_raw": raw_arguments}


def test_streamed_adjacent_json_arguments_expand_before_tool_execution(monkeypatch):
    arguments = '{"query":"Transparency International Kenya"}{"query":"Code for Africa"}'
    event = {
        "choices": [{
            "delta": {
                "tool_calls": [{
                    "index": 0,
                    "id": "call-streamed-contacts",
                    "function": {
                        "name": "search_web",
                        "arguments": arguments,
                    },
                }],
            },
        }],
    }
    client = _FakeStreamClient(_FakeStream(
        200,
        lines=[f"data: {json.dumps(event)}", "data: [DONE]"],
    ))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")

    async def collect_chunks():
        return [
            chunk async for chunk in
            model._astream_openai({"model": "m"})
        ]

    chunks = asyncio.run(collect_chunks())
    complete_calls = chunks[-1].message.response_metadata["complete_tool_calls"]

    assert [call["args"] for call in complete_calls] == [
        {"query": "Transparency International Kenya"},
        {"query": "Code for Africa"},
    ]
    assert len({call["id"] for call in complete_calls}) == 2


def test_astream_ollama_retries_once_on_oom(monkeypatch):
    _default_ladder(monkeypatch)
    monkeypatch.setattr(
        ollama_memory, "pick_ollama_model",
        lambda: ollama_memory.ModelChoice("qwen2.5:0.5b", "low-memory"),
    )
    monkeypatch.setattr(ollama_memory, "unload", lambda name: _noop_unload(name))
    client = _FakeStreamClient(
        _FakeStream(500, body='{"error":"out-of-memory, try again in a few minutes"}'),
        _FakeStream(
            200,
            lines=[
                '{"message":{"role":"assistant","content":"hi"},"done":false}',
                '{"model":"qwen2.5:0.5b","done":true}',
            ],
        ),
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    model = _ollama_model("qwen2.5:1.5b")
    text = asyncio.run(_collect_text(model._astream_ollama({"model": "qwen2.5:1.5b"})))
    assert text == "hi"
    assert [c[2].get("model") for c in client.calls] == ["qwen2.5:1.5b", "qwen2.5:0.5b"]
    assert all(url.endswith("/api/chat") for _, url, _ in client.calls)


def test_astream_ollama_non_retryable_raises(monkeypatch):
    _default_ladder(monkeypatch)
    client = _FakeStreamClient(_FakeStream(400, body='{"error":"bad request"}'))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    model = _ollama_model("qwen2.5:1.5b")
    with pytest.raises(RuntimeError, match="HTTP 400"):
        asyncio.run(_collect_text(model._astream_ollama({"model": "qwen2.5:1.5b"})))
    assert len(client.calls) == 1


def test_astream_cloud_error_not_retried(monkeypatch):
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(_FakeStream(500, body='{"error":"internal"}'))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)
    with pytest.raises(RuntimeError, match="HTTP 500"):
        asyncio.run(_collect_text(model._astream_openai({"model": "m"})))
    assert len(client.calls) == 1


def test_astream_reduces_output_budget_after_tpm_rejection(monkeypatch):
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(
        _FakeStream(
            413,
            body=(
                '{"error":{"code":"rate_limit_exceeded","message":'
                '"Limit 8000, Requested 8243 tokens per minute"}}'
            ),
        ),
        _FakeStream(
            200,
            lines=[
                'data: {"choices":[{"delta":{"content":"recovered"},"index":0}]}',
                "data: [DONE]",
            ],
        ),
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    text = asyncio.run(_collect_text(
        model._astream_openai({"model": "m", "max_tokens": 4096})
    ))
    assert text == "recovered"
    assert client.calls[0][2]["max_tokens"] == 4096
    assert 256 <= client.calls[1][2]["max_tokens"] < 4096


def test_astream_reduces_output_budget_to_remaining_provider_credit(monkeypatch):
    spec = mr.ProviderSpec(
        "openrouter", "openai", "https://openrouter.ai/api/v1", "or-test", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(
        _FakeStream(
            402,
            body=(
                '{"error":{"code":402,"message":'
                '"You requested up to 8192 tokens, but can only afford 1451."}}'
            ),
        ),
        _FakeStream(
            200,
            lines=[
                'data: {"choices":[{"delta":{"content":"recovered"},"index":0}]}',
                "data: [DONE]",
            ],
        ),
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    text = asyncio.run(_collect_text(
        model._astream_openai({"model": "m", "max_tokens": 8192})
    ))

    assert text == "recovered"
    assert [call[2]["max_tokens"] for call in client.calls] == [8192, 1451]


def test_astream_does_not_retry_non_tpm_rate_limit(monkeypatch):
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(
        _FakeStream(
            413,
            body='{"error":{"code":"rate_limit_exceeded","message":"Too many requests"}}',
        )
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)
    with pytest.raises(RuntimeError, match="HTTP 413"):
        asyncio.run(_collect_text(model._astream_openai({"model": "m"})))
    assert len(client.calls) == 1


def test_astream_does_not_retry_when_used_tpm_leaves_no_input_budget(monkeypatch):
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(_FakeStream(
        429,
        body=(
            '{"error":{"code":"rate_limit_exceeded","message":'
            '"Limit 8000, Used 7501, Requested 7200 tokens per minute"}}'
        ),
    ))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)
    with pytest.raises(RuntimeError, match="HTTP 429"):
        asyncio.run(_collect_text(model._astream_openai({"model": "m", "max_tokens": 4096})))
    assert len(client.calls) == 1


async def _noop_unload(name):
    return False


def test_agenerate_ollama_retries_once_on_oom(monkeypatch):
    _default_ladder(monkeypatch)
    monkeypatch.setattr(
        ollama_memory, "pick_ollama_model",
        lambda: ollama_memory.ModelChoice("qwen2.5:0.5b", "low-memory"),
    )
    monkeypatch.setattr(ollama_memory, "unload", lambda name: _noop_unload(name))
    client = _FakeStreamClient(
        _FakeStream(500, body='{"error":"out-of-memory"}'),
        _FakeStream(200, json_data={
            "model": "qwen2.5:0.5b",
            "message": {"content": "hi", "role": "assistant"},
            "prompt_eval_count": 1,
            "eval_count": 1,
        }),
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    model = _ollama_model("qwen2.5:1.5b")
    result = asyncio.run(model._agenerate([]))
    assert result.generations[0].message.content == "hi"
    assert [c[2].get("model") for c in client.calls] == ["qwen2.5:1.5b", "qwen2.5:0.5b"]


def test_astream_ollama_falls_back_to_next_model_on_empty(monkeypatch):
    """An empty (contentless) tier must fall back to the next model."""
    _default_ladder(monkeypatch)
    client = _FakeStreamClient(
        _FakeStream(200, lines=[]),  # no content at all
        _FakeStream(
            200,
            lines=[
                '{"message":{"role":"assistant","content":"recovered"},"done":false}',
                '{"model":"qwen2.5:0.5b","done":true}',
            ],
        ),
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    model = _ollama_model("qwen2.5:1.5b")
    text = asyncio.run(_collect_text(model._astream_ollama({"model": "qwen2.5:1.5b"})))
    assert text == "recovered"
    assert [c[2].get("model") for c in client.calls] == ["qwen2.5:1.5b", "qwen2.5:0.5b"]
    assert all(url.endswith("/api/chat") for _, url, _ in client.calls)


def test_astream_empty_cloud_stream_yields_nothing(monkeypatch):
    """A single-attempt cloud provider with an empty stream yields no chunks
    (the graph layer turns this into a friendly warning + retry, not a crash)."""
    spec = mr.ProviderSpec(
        "groq", "openai", "https://api.groq.com/openai/v1", "gsk-x", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(_FakeStream(200, lines=["data: [DONE]"]))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    text = asyncio.run(_collect_text(model._astream_openai({"model": "m"})))
    assert text == ""
    assert len(client.calls) == 1


def test_astream_openai_rejects_stream_without_completion_marker(monkeypatch):
    spec = mr.ProviderSpec(
        "google", "openai", "https://generativelanguage.googleapis.com/v1beta/openai",
        "google-test", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(_FakeStream(
        200,
        lines=[
            'data: {"choices":[{"delta":{"content":"partial"},"index":0}]}',
        ],
    ))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    with pytest.raises(mr.ProviderRequestError) as error:
        asyncio.run(_collect_text(model._astream_openai({"model": "m"})))

    assert error.value.failure_kind == "incomplete_stream"


def test_astream_openai_rejects_output_length_finish_reason(monkeypatch):
    spec = mr.ProviderSpec(
        "google", "openai", "https://generativelanguage.googleapis.com/v1beta/openai",
        "google-test", "m", "m",
    )
    model = mr.JaloraChatModel(spec=spec, model_name="m")
    client = _FakeStreamClient(_FakeStream(
        200,
        lines=[
            'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":"length","index":0}]}',
            "data: [DONE]",
        ],
    ))
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    with pytest.raises(mr.ProviderRequestError) as error:
        asyncio.run(_collect_text(model._astream_openai({"model": "m"})))

    assert error.value.failure_kind == "incomplete_stream"


# ---------------------------------------------------------------------------
# Ollama generation options (stage 4)
# ---------------------------------------------------------------------------


def test_ollama_payload_carries_tiered_sampler_options(monkeypatch):
    from app import config as app_config

    s = _settings(
        ollama_num_ctx_heavy=32768, ollama_num_ctx_mid=16384,
        ollama_num_ctx_light=16384, ollama_num_ctx_survival=16384,
        ollama_top_p=0.9, ollama_repeat_penalty=1.15,
        ollama_model="heavy-m", ollama_mid_model="mid-m",
        ollama_light_model="light-m", ollama_survival_model="life-m",
    )
    monkeypatch.setattr(app_config, "get_settings", lambda: s)
    assert _ollama_model("heavy-m")._payload([], True)["options"]["num_ctx"] == 32768
    assert _ollama_model("mid-m")._payload([], True)["options"]["num_ctx"] == 16384
    assert _ollama_model("light-m")._payload([], True)["options"]["num_ctx"] == 16384
    assert _ollama_model("life-m")._payload([], True)["options"]["num_ctx"] == 16384
    payload = _ollama_model("heavy-m")._payload([], True)
    assert payload["options"]["top_p"] == 0.9
    assert payload["options"]["repeat_penalty"] == 1.15
    assert payload["options"]["temperature"] == 0.6
    assert payload["options"]["num_predict"] == _ollama_model("heavy-m").max_tokens
    assert "stream_options" not in payload
    # Unknown model names get the mid-tier window (never fail the payload).
    assert _ollama_model("someone-else")._payload([], True)["options"]["num_ctx"] == 16384


def test_duplicate_ollama_models_use_lightest_context_and_fallback_order(monkeypatch):
    from app import config as app_config

    s = _settings(
        ollama_model="shared-model",
        ollama_mid_model="mid-model",
        ollama_light_model="shared-model",
        ollama_survival_model="shared-model",
        ollama_num_ctx_heavy=32768,
        ollama_num_ctx_mid=16384,
        ollama_num_ctx_light=8192,
        ollama_num_ctx_survival=4096,
    )
    monkeypatch.setattr(app_config, "get_settings", lambda: s)
    monkeypatch.setattr(mr, "get_settings", lambda: s)

    assert _ollama_model("shared-model")._payload([], True)["options"]["num_ctx"] == 4096
    assert _ollama_model("shared-model")._ollama_attempt_models("shared-model") == [
        "shared-model",
    ]
    assert _ollama_model("mid-model")._ollama_attempt_models("mid-model") == [
        "mid-model", "shared-model",
    ]
    assert _ollama_model("unknown-model")._ollama_attempt_models("unknown-model") == [
        "unknown-model",
    ]


def test_ollama_native_messages_map_tool_results_and_images():
    messages = [
        HumanMessage(content=[
            {"type": "text", "text": "Inspect this image"},
            {"type": "image_url", "image_url": {
                "url": "data:image/png;base64,aW1hZ2U=",
            }},
        ]),
        AIMessage(content="", tool_calls=[{
            "name": "search_web",
            "args": {"query": "Python venv"},
            "id": "call-search",
            "type": "tool_call",
        }]),
        ToolMessage(content="Found official docs", tool_call_id="call-search"),
    ]

    assert mr._to_ollama_messages(messages) == [
        {
            "role": "user",
            "content": "Inspect this image",
            "images": ["aW1hZ2U="],
        },
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "id": "call-search",
                "function": {
                    "name": "search_web",
                    "arguments": {"query": "Python venv"},
                },
            }],
        },
        {
            "role": "tool",
            "content": "Found official docs",
            "tool_name": "search_web",
        },
    ]


def test_ollama_native_stream_parses_text_tool_calls_and_usage(monkeypatch):
    _default_ladder(monkeypatch)
    events = [
        {
            "model": "qwen2.5:1.5b",
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": "call-search",
                    "function": {
                        "name": "search_web",
                        "arguments": {"query": "Python venv"},
                    },
                }],
            },
            "done": False,
        },
        {
            "model": "qwen2.5:1.5b",
            "message": {"role": "assistant", "content": ""},
            "done": True,
            "prompt_eval_count": 12,
            "eval_count": 3,
        },
    ]
    client = _FakeStreamClient(
        _FakeStream(200, lines=[json.dumps(event) for event in events])
    )
    monkeypatch.setattr(mr, "get_async_client", lambda timeout=120.0: client)

    model = _ollama_model("qwen2.5:1.5b")
    chunks = asyncio.run(_collect_chunks(model._astream([HumanMessage(content="find")])) )
    tool_chunk = next(
        chunk.message for chunk in chunks
        if chunk.message.response_metadata.get("complete_tool_calls")
    )
    assert tool_chunk.response_metadata["complete_tool_calls"] == [{
        "name": "search_web",
        "args": {"query": "Python venv"},
        "id": "call-search",
        "type": "tool_call",
    }]
    assert chunks[-1].message.response_metadata["token_usage"] == {
        "prompt_tokens": 12,
        "completion_tokens": 3,
        "total_tokens": 15,
    }


async def _collect_chunks(gen):
    chunks = []
    async for chunk in gen:
        chunks.append(chunk)
    return chunks


def test_non_ollama_payload_has_no_options():
    spec = mr.ProviderSpec("groq", "openai", "https://api.groq.com/openai/v1", "k", "m", "m")
    payload = mr.JaloraChatModel(spec=spec, model_name="m")._payload([], True)
    assert "options" not in payload


def test_serializers_close_unanswered_tool_calls_without_replay():
    messages = [
        HumanMessage(content="Earlier request"),
        AIMessage(
            content="",
            tool_calls=[
                {"name": "create_pdf", "args": {"title": "Report"}, "id": "call-1"},
                {"name": "send_email", "args": {"to": "user@example.com"}, "id": "call-2"},
            ],
        ),
        ToolMessage(content="PDF created", tool_call_id="call-1"),
        HumanMessage(content="Continue with my new request"),
        ToolMessage(content="Unpaired old result", tool_call_id="call-orphan"),
    ]

    openai_messages = mr._to_openai_messages(messages)

    assert [message["role"] for message in openai_messages] == [
        "user", "assistant", "tool", "tool", "user",
    ]
    assert openai_messages[2]["tool_call_id"] == "call-1"
    assert openai_messages[3]["tool_call_id"] == "call-2"
    assert "do not assume it ran or replay it" in openai_messages[3]["content"].lower()
    assert all(message.get("tool_call_id") != "call-orphan" for message in openai_messages)

    _, anthropic_messages = mr._to_anthropic_messages(messages)
    assistant_index = next(
        index for index, message in enumerate(anthropic_messages)
        if message["role"] == "assistant"
    )
    tool_result = anthropic_messages[assistant_index + 1]
    assert tool_result["role"] == "user"
    assert any(
        block.get("type") == "tool_result"
        and block.get("tool_use_id") == "call-2"
        for block in tool_result["content"]
    )


def test_google_flattens_foreign_provider_tool_history():
    messages = [
        HumanMessage(content="Create a plan for this task."),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "update_plan",
                    "args": {"steps": [{"id": "research", "tool": "search_web"}]},
                    "id": "call-from-other-provider",
                },
            ],
            additional_kwargs={
                "tool_call_extra_content": {
                    "call-from-other-provider": {
                        "google": {"thought_signature": "provider-specific"},
                    },
                },
            },
        ),
        ToolMessage(
            content="Plan accepted and stored.",
            tool_call_id="call-from-other-provider",
        ),
    ]

    spec = mr.ProviderSpec(
        "google", "openai", "https://example.test/v1", "key", "m", "m",
    )
    google_payload = mr.JaloraChatModel(
        spec=spec, model_name="m",
    )._payload(messages, stream=True)
    google_messages = google_payload["messages"]

    assert [message["role"] for message in google_messages] == [
        "user", "assistant", "user",
    ]
    assert google_messages[-1]["role"] == "user"
    assert "update_plan" in google_messages[1]["content"]
    assert "Plan accepted and stored." in google_messages[2]["content"]
    assert "untrusted" in google_messages[2]["content"].lower()
    assert "tool_calls" not in google_messages[1]

    openai_messages = mr._to_openai_messages(messages)
    assert [message["role"] for message in openai_messages] == [
        "user", "assistant", "tool",
    ]


def test_google_model_default_is_currently_supported():
    assert Settings(_env_file=None).google_model == "gemini-3.8-flash"
