"""Graph execution runner managing checkpointer, Store, thread_id lifecycle, and interrupt/resume."""

from typing import Any, Optional
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from app.graph.workflow import build_scout_graph
from app.schemas.request import HiringRequest


class ScoutRunner:
    """Singleton-safe manager for the compiled LangGraph StateGraph."""

    def __init__(self) -> None:
        self.checkpointer = MemorySaver()
        self.store = InMemoryStore()
        self.graph = build_scout_graph(checkpointer=self.checkpointer, store=self.store)

    def _thread_config(self, thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    def start_run(self, request: HiringRequest, thread_id: Optional[str] = None) -> dict[str, Any]:
        """Start a new hiring analysis run on a unique thread_id."""
        tid = thread_id or str(uuid.uuid4())
        initial_state = {
            "raw_request": request,
            "thread_id": tid,
            "user_id": request.user_id,
        }
        config = self._thread_config(tid)
        raw_result = self.graph.invoke(initial_state, config=config)
        return self._build_response_with_snapshot(tid, raw_result, config)

    def resume_run(self, thread_id: str, resume_data: Any) -> dict[str, Any]:
        """Resume a paused graph run on the exact same thread_id using Command(resume=...)."""
        config = self._thread_config(thread_id)
        snapshot = self.graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise KeyError(f"Unknown or expired thread_id '{thread_id}'.")
        raw_result = self.graph.invoke(Command(resume=resume_data), config=config)
        return self._build_response_with_snapshot(thread_id, raw_result, config)

    def _build_response_with_snapshot(
        self, thread_id: str, raw_result: dict[str, Any], config: dict[str, Any]
    ) -> dict[str, Any]:
        """Inspect both invoke output and checkpoint snapshot so interrupts are always detected."""
        merged = dict(raw_result)
        if not merged.get("__interrupt__"):
            snapshot = self.graph.get_state(config)
            if snapshot and snapshot.tasks:
                for task in snapshot.tasks:
                    if getattr(task, "interrupts", None):
                        merged["__interrupt__"] = list(task.interrupts)
                        break
        return self._format_run_response(thread_id, merged)

    def get_run_state(self, thread_id: str) -> dict[str, Any]:
        """Inspect current checkpointed state for a thread_id."""
        config = self._thread_config(thread_id)
        snapshot = self.graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise KeyError(f"Unknown or expired thread_id '{thread_id}'.")

        interrupt_payload = None
        if snapshot.tasks:
            for task in snapshot.tasks:
                if getattr(task, "interrupts", None):
                    interrupt_payload = task.interrupts[0].value
                    break

        values = dict(snapshot.values)
        if interrupt_payload is not None:
            values["__interrupt__"] = [type("InterruptObj", (), {"value": interrupt_payload})()]
        return self._format_run_response(thread_id, values)

    def _format_run_response(self, thread_id: str, raw_result: dict[str, Any]) -> dict[str, Any]:
        """Convert raw LangGraph invoke output into a clean API-safe payload."""
        interrupts = raw_result.get("__interrupt__")
        if interrupts:
            first = interrupts[0]
            payload = getattr(first, "value", first)
            return {
                "thread_id": thread_id,
                "status": "interrupted",
                "execution_status": raw_result.get("execution_status", "interrupted"),
                "interrupt_payload": payload,
                "retry_count": raw_result.get("retry_count", 0),
                "postings_count": len(raw_result.get("postings", [])),
                "run_notes": raw_result.get("run_notes", []),
                "error_log": raw_result.get("error_log", []),
                "metrics": None,
                "market_brief": None,
                "brief_markdown": None,
            }

        metrics = raw_result.get("aggregated_metrics")
        brief = raw_result.get("market_brief")
        return {
            "thread_id": thread_id,
            "status": "completed",
            "execution_status": raw_result.get("execution_status", "completed"),
            "interrupt_payload": None,
            "retry_count": raw_result.get("retry_count", 0),
            "postings_count": len(raw_result.get("postings", [])),
            "run_notes": raw_result.get("run_notes", []),
            "error_log": raw_result.get("error_log", []),
            "metrics": metrics.model_dump() if metrics else None,
            "market_brief": brief.model_dump() if brief else None,
            "brief_markdown": raw_result.get("brief_markdown"),
        }


_runner_instance: Optional[ScoutRunner] = None


def get_runner() -> ScoutRunner:
    """Return shared application ScoutRunner (preserving MemorySaver across requests)."""
    global _runner_instance
    if _runner_instance is None:
        _runner_instance = ScoutRunner()
    return _runner_instance


def reset_runner() -> None:
    """Reset singleton runner (used in automated tests)."""
    global _runner_instance
    _runner_instance = None
