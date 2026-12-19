#!/usr/bin/env python3
"""Runnable offline demo (no API keys required)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "src"
if str(src) not in sys.path:
    sys.path.insert(0, str(src))

from enterprise_agent_runtime.demo import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
