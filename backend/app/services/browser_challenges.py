"""Identify website security checks that require a human to complete."""
from __future__ import annotations

import re

_CHALLENGE_PATTERNS = {
    "captcha": re.compile(r"\b(?:captcha|recaptcha|hcaptcha)\b", re.IGNORECASE),
    "mfa": re.compile(
        r"\b(?:two[- ]factor|multi[- ]factor|mfa|2fa|one[- ]time (?:code|password)|"
        r"verification code|security code|authenticator|passcode|enter (?:the )?code)\b",
        re.IGNORECASE,
    ),
}


def detect_human_handoff(text: str) -> dict[str, object]:
    matches = [
        kind for kind, pattern in _CHALLENGE_PATTERNS.items()
        if pattern.search(text)
    ]
    return {
        "required": bool(matches),
        "challenge_types": matches,
        "instruction": (
            "Complete this security check yourself in Jalora's browser controls. "
            "Jalora will not solve or bypass CAPTCHA or MFA challenges."
            if matches else ""
        ),
    }
