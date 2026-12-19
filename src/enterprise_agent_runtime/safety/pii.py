"""PII / secret redaction for prompts, tool I/O, and audit logs."""

from __future__ import annotations

import re
from dataclasses import dataclass

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"\b(?:\+?86)?1[3-9]\d{9}\b|\b\+?1?\d{10,14}\b")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
_API_KEY = re.compile(r"\b(?:sk|rk|key)-[A-Za-z0-9]{16,}\b")
_ID_CARD = re.compile(
    r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"
)


@dataclass
class RedactionResult:
    text: str
    counts: dict[str, int]
    redacted: bool


class PiiRedactor:
    def redact(self, text: str | None) -> RedactionResult:
        if not text:
            return RedactionResult(text="", counts={}, redacted=False)
        counts: dict[str, int] = {}
        out = text

        def _sub(pattern: re.Pattern[str], label: str, current: str) -> str:
            def repl(_m: re.Match[str]) -> str:
                counts[label] = counts.get(label, 0) + 1
                return f"[{label}]"

            return pattern.sub(repl, current)

        out = _sub(_EMAIL, "REDACTED_EMAIL", out)
        out = _sub(_ID_CARD, "REDACTED_NATIONAL_ID", out)
        out = _sub(_SSN, "REDACTED_SSN", out)
        out = _sub(_API_KEY, "REDACTED_SECRET", out)
        out = _sub(_CARD, "REDACTED_CARD", out)
        out = _sub(_PHONE, "REDACTED_PHONE", out)
        return RedactionResult(text=out, counts=counts, redacted=bool(counts))
