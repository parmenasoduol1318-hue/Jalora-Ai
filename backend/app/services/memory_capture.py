"""Explicit memory capture from chat messages (spec §13).

Only clearly explicit requests are stored ("remember that ...", "don't forget ...",
"my name is ..."); nothing sensitive or inferred is ever written. The agent can
of course still use the `store_memory` tool — this path captures the USER's own
words before the model runs, so the current turn already sees them.
"""
from __future__ import annotations

import re

_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"^\s*(?:please\s+)?(?:remember(?:\s+that)?|don'?t forget(?:\s+that)?|"
        r"note that|keep in mind(?:\s+that)?)\s*[,:]?\s+"
        r"(?P<content>(?!(?:this|that|these|those|it|them|him|her)\b).+)$",
        re.I | re.S,
    ),
    re.compile(
        r"^\s*from now on\s*[,:]?\s+(?P<content>.+)$",
        re.I | re.S,
    ),
    re.compile(
        r"^\s*my\s+(?P<field>name|email|email address|phone|phone number|birthday|"
        r"company|job title|favourite color|favorite color|home town|hometown)"
        r"\s+is\s+(?P<value>.+)$",
        re.I | re.S,
    ),
]

_PROJECT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"^\s*we\s+(?:decided|agreed|chose|selected|will use|will adopt|will build)\b"
        r".+$",
        re.I | re.S,
    ),
    re.compile(
        r"^\s*(?:project|for (?:the )?project)\s+"
        r"(?:decision|requirement|status|progress|milestone)\s*[:\-]\s*.+$",
        re.I | re.S,
    ),
]

_PROJECT_SUPERSESSION_PATTERN = re.compile(
    r"^\s*we\s+(?:changed|revised|updated)\s+(?:our\s+)?"
    r"(?P<subject>.+?)\s+from\s+(?P<old>[^.;\n]+?)\s+to\s+"
    r"(?P<new>[^.;\n]+)[.!?]?\s*$",
    re.I,
)
_NAMED_PROJECT_PATTERN = re.compile(
    r"^\s*project\s+(?P<topic>[^:\n]{1,80})\s*:\s*(?P<update>.+)$",
    re.I | re.S,
)

_MAX_LEN = 500


def extract_project_memory_supersession(text: str) -> tuple[str, str] | None:
    """Return the explicitly replaced value and the complete new statement."""
    if not text or not text.strip():
        return None
    match = _PROJECT_SUPERSESSION_PATTERN.match(text)
    if not match:
        return None
    old_value = " ".join(match.group("old").split())
    subject = match.group("subject").strip()
    content = " ".join(text.split())
    if not subject or not old_value or len(content) > _MAX_LEN:
        return None
    return old_value, content


def extract_project_memory(text: str) -> str | None:
    """Return a short, clearly stated project decision/update, not brainstorming."""
    if not text or not text.strip():
        return None
    for pattern in _PROJECT_PATTERNS:
        if pattern.match(text):
            content = " ".join(text.split())
            return content[:_MAX_LEN]
    return None


def extract_named_project_memory(text: str) -> tuple[str, str] | None:
    """Extract a project topic only when the user explicitly names it."""
    if not text or not text.strip():
        return None
    match = _NAMED_PROJECT_PATTERN.match(text)
    if not match:
        return None
    topic = " ".join(match.group("topic").split()).strip()
    update = extract_project_memory(match.group("update"))
    if not topic or update is None:
        return None
    return topic, update


def extract_explicit_memory(text: str) -> str | None:
    """Return the memory content when the message is an explicit remember
    request, else None. Empty/whitespace-only results become None."""
    if not text or not text.strip():
        return None
    for pattern in _PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        groups = match.groupdict()
        if groups.get("field"):
            content = f"The user's {groups['field']} is {groups['value'].strip()}."
        else:
            content = (groups.get("content") or "").strip()
        content = " ".join(content.split())
        if not content:
            return None
        return content[:_MAX_LEN]
    return None
