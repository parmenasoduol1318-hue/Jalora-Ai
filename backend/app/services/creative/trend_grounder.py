"""Trend and public-office entity grounding for Creative Studio prompts."""
from __future__ import annotations

import re

from app.services.search_service import is_kenya_president_query, search


PRESIDENT_FACTS = {
    "kenya": {
        "entity": "William Ruto",
        "office": "President of Kenya",
        "context": "Use a clearly editorial or synthetic framing. Do not imply an authentic recording.",
    },
}


async def resolve_grounding(prompt: str) -> dict:
    """Resolve current-office and live-trend context before generation."""
    text = (prompt or "").strip()
    grounded: dict = {
        "prompt": text,
        "grounded": False,
        "source": None,
        "entity": None,
        "policy": "Use a clear synthetic/AI-generated label for photorealistic public figures.",
    }
    if not text:
        return grounded

    if is_kenya_president_query(text):
        fact = PRESIDENT_FACTS["kenya"]
        grounded.update({
            "grounded": True,
            "entity": fact["entity"],
            "office": fact["office"],
            "context": fact["context"],
        })
        try:
            results = await search(
                "official President of Kenya William Ruto official presidency",
                max_results=5,
            )
            if results:
                grounded["source"] = results[0].url
        except Exception:
            grounded["source"] = "https://www.president.go.ke/"

    # Live trend grounding is bounded and only activated for explicit trend terms.
    if re.search(r"\b(trending|viral|current trend|news|meme)\b", text, re.I):
        try:
            results = await search(text, max_results=8)
            grounded["trends"] = [
                {"title": item.title, "url": item.url, "snippet": item.snippet}
                for item in results[:8]
            ]
            grounded["grounded"] = grounded["grounded"] or bool(results)
        except Exception:
            grounded["trends"] = []
    return grounded

