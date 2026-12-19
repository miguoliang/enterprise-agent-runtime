"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from enterprise_agent_runtime.api.routes import router
from enterprise_agent_runtime.config import Settings, get_settings
from enterprise_agent_runtime.runtime import AgentRuntime


def create_app(settings: Settings | None = None, runtime: AgentRuntime | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owned = runtime is None
        app.state.runtime = runtime or AgentRuntime(settings)
        try:
            yield
        finally:
            if owned:
                app.state.runtime.close()

    app = FastAPI(
        title="Enterprise Agent Runtime",
        version="0.1.0",
        description="Multi-agent orchestration, MCP tooling, hybrid RAG, and model gateway.",
        lifespan=lifespan,
    )
    app.include_router(router)
    return app


app = create_app()
