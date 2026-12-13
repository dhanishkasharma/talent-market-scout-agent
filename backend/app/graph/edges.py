"""Conditional routing edges and Send() batch dispatcher for the LangGraph workflow."""

from typing import Union

from langgraph.types import Send

from app.config import get_settings
from app.graph.state import ScoutState


def route_after_validation(state: ScoutState) -> str:
    """Conditional edge #1: Skip clarification if clear, else pause at clarify_interrupt_node."""
    if state.get("is_clear", False):
        return "plan_search_node"
    return "clarify_interrupt_node"


def route_after_plan(state: ScoutState) -> str:
    """Conditional edge #2 (Recommended): Pause for plan approval if enabled, else fetch directly."""
    req = state["resolved_request"]
    if req.enable_plan_approval and not state.get("search_plan_approved", False):
        return "approve_plan_interrupt_node"
    return "fetch_postings_node"


def route_after_count_evaluation(state: ScoutState) -> Union[str, list[Send]]:
    """Conditional edge #3 & #4 + Send API fan-out:
    - If too few postings AND retries < max_search_retries (2): broaden_search_node.
    - Else if 0 postings: skip batching and route straight to merge_metrics_node.
    - Else: fan out parallel Send() tasks to analyze_batch_node for each batch.
    """
    settings = get_settings()
    postings = state.get("postings", [])
    retry_count = state.get("retry_count", 0)

    if len(postings) < settings.min_postings_threshold and retry_count < settings.max_search_retries:
        return "broaden_search_node"

    batches = state.get("batches", [])
    if not batches:
        return "merge_metrics_node"

    target_role = state["resolved_request"].role
    return [
        Send(
            "analyze_batch_node",
            {
                "batch": batch,
                "batch_index": idx,
                "target_role": target_role,
            },
        )
        for idx, batch in enumerate(batches)
    ]
