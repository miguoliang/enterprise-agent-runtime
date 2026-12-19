"""Typed runtime settings. Offline mock mode is the default (no API keys)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EAR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: str = "dev"
    mock_mode: bool = True
    log_level: str = "INFO"
    data_dir: Path = Path("./data")
    reports_dir: Path = Path("./reports")

    checkpoint_backend: str = "sqlite"  # sqlite | postgres | memory
    sqlite_path: Path = Path("./data/checkpoints.sqlite")
    app_db_path: Path = Path("./data/runtime.sqlite")
    postgres_dsn: str | None = None

    llm_provider: str = "mock"  # mock | openai | anthropic | vllm | litellm
    llm_model: str = "mock/enterprise-small"
    llm_fallback_model: str = "mock/enterprise-small"
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    vllm_base_url: str = "http://localhost:8001/v1"
    vllm_model: str = "qwen2.5-14b-instruct"

    task_token_budget: int = 8000
    tenant_token_budget: int = 50000
    rate_limit_qps: float = 8.0
    cache_ttl_seconds: int = 300
    circuit_failure_threshold: int = 3
    circuit_reset_seconds: float = 30.0

    knowledge_dir: Path = Path("./data/knowledge")
    eval_dataset: Path = Path("./data/eval/dataset.json")
    retrieval_top_k: int = 8
    rerank_top_k: int = 4
    vector_backend: str = "memory"  # memory | milvus
    milvus_uri: str = "http://localhost:19530"
    reranker: str = "local"  # local | bge
    embedding_dim: int = 256

    otel_enabled: bool = True
    otel_exporter: str = "console"  # console | otlp | none
    otel_endpoint: str = "http://localhost:4318/v1/traces"
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "http://localhost:3000"

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    default_tenant: str = "acme-corp"
    default_role: str = "operator"

    repo_root: Path = Field(default_factory=_repo_root)

    def resolve(self) -> Settings:
        """Resolve relative paths against the repository root when they exist."""
        root = self.repo_root
        for name in (
            "data_dir",
            "reports_dir",
            "sqlite_path",
            "app_db_path",
            "knowledge_dir",
            "eval_dataset",
        ):
            value = getattr(self, name)
            path = Path(value)
            if not path.is_absolute():
                candidate = root / path
                setattr(self, name, candidate)
        return self

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.app_db_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings().resolve()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
