from __future__ import annotations

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.demo import run_demo


def test_offline_demo(tmp_settings: Settings) -> None:
    view = run_demo(auto_approve=True, settings=tmp_settings)
    assert view["status"] == "completed"
    assert any(a.get("name") == "erp.create_po" and a.get("ok") for a in view["actions"])
