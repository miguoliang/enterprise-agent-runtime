"""LangGraph StateGraph: Planner → Researcher → Executor → HITL → Reviewer."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from enterprise_agent_runtime.agents.nodes import make_nodes
from enterprise_agent_runtime.agents.state import AgentState


def build_graph(runtime: Any, checkpointer: Any | None = None):
    nodes = make_nodes(runtime)
    workflow = StateGraph(AgentState)
    workflow.add_node("planner", nodes["planner"])
    workflow.add_node("researcher", nodes["researcher"])
    workflow.add_node("executor", nodes["executor"])
    workflow.add_node("approval_gate", nodes["approval_gate"])
    workflow.add_node("reviewer", nodes["reviewer"])
    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "researcher")
    workflow.add_edge("researcher", "executor")
    workflow.add_edge("executor", "approval_gate")
    workflow.add_edge("approval_gate", "reviewer")
    workflow.add_edge("reviewer", END)
    return workflow.compile(checkpointer=checkpointer)


def thread_config(task_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": task_id}}


def interrupt_payloads(graph: Any, config: dict[str, Any], result: Any = None) -> list[Any]:
    payloads: list[Any] = []
    if result is not None:
        interrupts = getattr(result, "interrupts", None)
        if interrupts:
            payloads.extend(_unwrap_interrupt(i) for i in interrupts)
        elif isinstance(result, dict) and result.get("__interrupt__"):
            payloads.extend(_unwrap_interrupt(i) for i in result["__interrupt__"])
    try:
        snapshot = graph.get_state(config)
    except Exception:  # noqa: BLE001
        return payloads
    tasks = getattr(snapshot, "tasks", ()) or ()
    for task in tasks:
        for item in getattr(task, "interrupts", ()) or ():
            payloads.append(_unwrap_interrupt(item))
    return payloads


def _unwrap_interrupt(item: Any) -> Any:
    return getattr(item, "value", item)


def is_waiting(graph: Any, config: dict[str, Any]) -> bool:
    snapshot = graph.get_state(config)
    if interrupt_payloads(graph, config):
        return True
    nxt = getattr(snapshot, "next", ()) or ()
    return bool(nxt)
