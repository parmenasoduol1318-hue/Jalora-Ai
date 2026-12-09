from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.services import embeddings


def test_auto_embeddings_do_not_contact_disconnected_ollama(monkeypatch):
    settings = SimpleNamespace(
        embedding_provider="auto",
        openai_api_key=None,
        ollama_enabled=False,
        ollama_base_url="http://localhost:11434",
    )
    monkeypatch.setattr(embeddings, "get_settings", lambda: settings)

    async def fail_if_called(*args, **kwargs):
        raise AssertionError("disconnected Ollama was contacted")

    monkeypatch.setattr(embeddings, "_ollama_embed", fail_if_called)

    vectors, backend = asyncio.run(embeddings.embed_texts(["hello"]))

    assert backend == "local-hash"
    assert len(vectors) == 1


def test_explicit_ollama_embeddings_require_an_enabled_connection(monkeypatch):
    settings = SimpleNamespace(
        embedding_provider="ollama",
        openai_api_key=None,
        ollama_enabled=False,
        ollama_base_url="http://localhost:11434",
    )
    monkeypatch.setattr(embeddings, "get_settings", lambda: settings)

    with pytest.raises(RuntimeError, match="Ollama embeddings are disabled"):
        asyncio.run(embeddings.embed_texts(["hello"]))
