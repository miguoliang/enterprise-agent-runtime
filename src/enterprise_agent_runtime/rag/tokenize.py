"""Bilingual tokenizer: latin words + CJK uni/bigrams."""

from __future__ import annotations

import re

_LATIN = re.compile(r"[a-z0-9_]+")
_CJK = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = _LATIN.findall(lowered)
    for span in _CJK.findall(lowered):
        tokens.extend(list(span))
        tokens.extend(span[i : i + 2] for i in range(len(span) - 1))
    return tokens
