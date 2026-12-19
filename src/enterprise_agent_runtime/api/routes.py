from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from enterprise_agent_runtime.api.deps import get_runtime
from enterprise_agent_runtime.api.schemas import (
    ApprovalDecision,
    HealthOut,
    TaskCreate,
    TaskOut,
)
from enterprise_agent_runtime.exceptions import (
    AgentRuntimeError,
    ContentFilterBlocked,
    TaskNotFound,
)
from enterprise_agent_runtime.runtime import AgentRuntime

router = APIRouter()


@router.get("/health", response_model=HealthOut)
def health(runtime: AgentRuntime = Depends(get_runtime)) -> HealthOut:
    s = runtime.settings
    return HealthOut(
        status="ok",
        mock_mode=s.mock_mode,
        checkpoint_backend=s.checkpoint_backend,
        llm_provider=s.llm_provider,
    )


@router.post("/v1/tasks", response_model=TaskOut)
def create_task(body: TaskCreate, runtime: AgentRuntime = Depends(get_runtime)) -> TaskOut:
    try:
        view = runtime.submit_task(
            body.goal,
            tenant_id=body.tenant_id,
            actor_id=body.actor_id,
            actor_role=body.actor_role,
        )
    except ContentFilterBlocked as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AgentRuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return TaskOut.model_validate(view)


@router.get("/v1/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: str, runtime: AgentRuntime = Depends(get_runtime)) -> TaskOut:
    try:
        return TaskOut.model_validate(runtime.get_task(task_id))
    except TaskNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/v1/tasks/{task_id}/checkpoints")
def list_checkpoints(task_id: str, runtime: AgentRuntime = Depends(get_runtime)):
    try:
        runtime.get_task(task_id)
    except TaskNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"task_id": task_id, "checkpoints": runtime.checkpoints_for(task_id)}


@router.post("/v1/tasks/{task_id}/approvals/{approval_id}", response_model=TaskOut)
def decide_approval(
    task_id: str,
    approval_id: str,
    body: ApprovalDecision,
    runtime: AgentRuntime = Depends(get_runtime),
) -> TaskOut:
    try:
        view = runtime.approve(task_id, approval_id, approved=body.approved, actor_id=body.actor_id)
    except TaskNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AgentRuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return TaskOut.model_validate(view)


@router.post("/v1/tasks/{task_id}/retry", response_model=TaskOut)
def retry_task(task_id: str, runtime: AgentRuntime = Depends(get_runtime)) -> TaskOut:
    try:
        return TaskOut.model_validate(runtime.retry_task(task_id))
    except TaskNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/v1/audit")
def query_audit(
    tenant_id: str | None = None,
    task_id: str | None = None,
    event_type: str | None = None,
    limit: int = Query(default=50, le=500),
    runtime: AgentRuntime = Depends(get_runtime),
):
    return {
        "events": runtime.audit.query(
            tenant_id=tenant_id, task_id=task_id, event_type=event_type, limit=limit
        )
    }


@router.get("/v1/metrics")
def metrics(runtime: AgentRuntime = Depends(get_runtime)):
    return {
        "gateway": runtime.gateway.metrics(),
        "counters": runtime.metrics.snapshot(),
        "retrieval": runtime.retriever.stats(),
    }


@router.get("/v1/prompts/{name}")
def prompt_history(name: str, runtime: AgentRuntime = Depends(get_runtime)):
    return {
        "name": name,
        "active": runtime.prompts.get(name).__dict__,
        "history": [p.__dict__ for p in runtime.prompts.history(name)],
    }


@router.post("/v1/prompts/{name}/rollback/{version}")
def rollback_prompt(name: str, version: str, runtime: AgentRuntime = Depends(get_runtime)):
    record = runtime.prompts.rollback(name, version)
    return record.__dict__
