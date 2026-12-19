from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from enterprise_agent_runtime.config import Settings
from enterprise_agent_runtime.runtime import AgentRuntime


@pytest.fixture()
def tmp_settings(tmp_path: Path) -> Settings:
    settings = Settings(
        mock_mode=True,
        checkpoint_backend="sqlite",
        sqlite_path=tmp_path / "checkpoints.sqlite",
        app_db_path=tmp_path / "runtime.sqlite",
        knowledge_dir=ROOT / "data" / "knowledge",
        eval_dataset=ROOT / "data" / "eval" / "dataset.json",
        llm_provider="mock",
        llm_model="mock/enterprise-small",
        llm_fallback_model="mock/enterprise-small",
        otel_enabled=True,
        otel_exporter="none",
        task_token_budget=8000,
        tenant_token_budget=50000,
        reports_dir=tmp_path / "reports",
        data_dir=tmp_path,
        repo_root=ROOT,
    )
    settings.ensure_dirs()
    return settings


@pytest.fixture()
def runtime(tmp_settings: Settings) -> AgentRuntime:
    rt = AgentRuntime(tmp_settings)
    yield rt
    rt.close()
