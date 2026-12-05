"""Optional live smoke test for configured chat providers.

Run from ``backend`` with ``python scripts/verify_providers.py``. The script
uses only environment-configured credentials and never prints prompts, replies,
or key material.
"""
from __future__ import annotations

import asyncio
import importlib
import time
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from app.services.model_router import ModelRouter

importlib.import_module("app.services.provider_extensions")


def _tool_schema() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "verification_ping",
            "description": "Return a short verification string.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
                "additionalProperties": False,
            },
        },
    }


async def _verify_provider(router: ModelRouter, name: str) -> dict[str, Any]:
    spec = router.specs[name]
    model_name = spec.default_model
    result: dict[str, Any] = {
        "provider": name,
        "model": model_name,
        "configured": router.is_configured(name),
        "available": False,
        "tool_calling": False,
    }
    if not result["configured"]:
        result["reason"] = "missing API key or provider configuration"
        return result

    model = router.get_model(
        router.route(provider_override=name, model_override=model_name)
    )
    started = time.monotonic()
    try:
        response = await model.ainvoke([
            HumanMessage(content="Reply with the single word: ready")
        ])
        result["latency_ms"] = round((time.monotonic() - started) * 1000)
        if not isinstance(response, AIMessage) or not response.content:
            result["reason"] = "no text response"
            return result
        result["available"] = True

        tool_started = time.monotonic()
        tool_response = await model.bind_tools([_tool_schema()]).ainvoke([
            HumanMessage(
                content=(
                    "Call verification_ping exactly once with value set to 'ready'. "
                    "Do not answer in text."
                )
            )
        ])
        result["tool_latency_ms"] = round((time.monotonic() - tool_started) * 1000)
        result["tool_calling"] = bool(
            isinstance(tool_response, AIMessage) and tool_response.tool_calls
        )
        if not result["tool_calling"]:
            result["tool_reason"] = "model did not return a tool call"
    except Exception as exc:  # noqa: BLE001 - report this provider without secrets
        result["latency_ms"] = round((time.monotonic() - started) * 1000)
        result["reason"] = type(exc).__name__
    return result


async def main() -> None:
    router = ModelRouter()
    results = [
        await _verify_provider(router, name)
        for name in router.specs
    ]
    for result in results:
        print(
            f"{result['provider']}/{result['model']}: "
            f"{'OK' if result['available'] else 'FAILED'} "
            f"latency={result.get('latency_ms', 'n/a')}ms "
            f"tool_calling={result['tool_calling']} "
            f"reason={result.get('reason') or result.get('tool_reason', '-')}"
        )


if __name__ == "__main__":
    asyncio.run(main())
