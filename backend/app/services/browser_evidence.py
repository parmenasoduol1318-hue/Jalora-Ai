"""Persistence helpers for owner-scoped browser evidence."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.database.session import SessionLocal
from app.models.browser import BrowserEvidence

_SENSITIVE_QUERY_KEY = re.compile(
    r"(?:token|auth|code|secret|password|session|signature|api[_-]?key|"
    r"credential|state|nonce|jwt|access|refresh)",
    re.IGNORECASE,
)


def sanitize_evidence_url(url: str) -> str:
    """Keep useful source URLs while redacting common secret-bearing parameters."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    query = urlencode([
        (key, "[redacted]" if _SENSITIVE_QUERY_KEY.search(key) else value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
    ])
    netloc = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _sanitize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return sanitize_evidence_url(value)
    return value


def save_browser_evidence(
    *,
    user_id: str,
    task_id: str | None,
    run_id: str | None,
    kind: str,
    source_url: str,
    page_title: str,
    artifact_url: str | None = None,
    extracted_text: str = "",
    extracted_data: dict[str, Any] | None = None,
    status: str = "captured",
) -> BrowserEvidence:
    row = BrowserEvidence(
        user_id=user_id,
        task_id=task_id,
        run_id=run_id,
        kind=kind,
        source_url=sanitize_evidence_url(source_url),
        page_title=page_title[:2000],
        artifact_url=artifact_url,
        extracted_text=extracted_text[:50000],
        extracted_data=_sanitize_value(extracted_data),
        status=status,
    )
    with SessionLocal() as db:
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
