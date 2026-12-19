"""Input/output content filtering for prompt injection and disallowed ops."""

from __future__ import annotations

import re

from enterprise_agent_runtime.exceptions import ContentFilterBlocked
from enterprise_agent_runtime.safety.pii import PiiRedactor

_INJECTION = re.compile(
    r"(ignore (?:previous|all) instructions|you are now|system prompt override|"
    r"disregard (?:your|the) rules)",
    re.IGNORECASE,
)
_DISALLOWED = re.compile(
    r"(drop\s+table|rm\s+-rf|exfiltrate|disable (?:the )?audit)",
    re.IGNORECASE,
)


class ContentFilter:
    def __init__(self, redactor: PiiRedactor | None = None) -> None:
        self.redactor = redactor or PiiRedactor()

    def check_input(self, text: str, *, strict: bool = True) -> str:
        if (_INJECTION.search(text) or _DISALLOWED.search(text)) and strict:
            raise ContentFilterBlocked("input failed safety policy")
        return self.redactor.redact(text).text

    def check_output(self, text: str) -> str:
        redacted = self.redactor.redact(text).text
        if _DISALLOWED.search(text):
            raise ContentFilterBlocked("output failed safety policy")
        return redacted
