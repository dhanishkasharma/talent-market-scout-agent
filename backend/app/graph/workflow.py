"""Builds and compiles the Talent Market Scout LangGraph StateGraph."""

from typing import Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from app.graph.edges import (
    route_after_count_evaluation,
    route_after_plan,
    route_after_validation,
)
from app.graph.nodes import (
    analyze_batch_node,
    approve_plan_interrupt_node,
    broaden_search_node,
    clarify_interrupt_node,
    evaluate_posting_count_node,
    fetch_postings_node,
    format_outputs_node,
    generate_brief_node,
    intake_node,
    merge_metrics_node,
    normalize_and_dedupe_node,
    plan_search_node,
    resolve_request_node,
    validate_request_node,
)
from app.graph.state import ScoutState


def build_scout_graph(
    checkpointer: Optional[BaseCheckpointSaver] = None,
    store: Optional[BaseStore] = None,
):
    """Construct and compile the complete Talent Market Scout StateGraph."""
    builder = StateGraph(ScoutState)

    # Register nodes
    builder.add_node("intake_node", intake_node)
    builder.add_node("validate_request_node", validate_request_node)
    builder.add_node("clarify_interrupt_node", clarify_interrupt_node)
    builder.add_node("resolve_request_node", resolve_request_node)
    builder.add_node("plan_search_node", plan_search_node)
    builder.add_node("approve_plan_interrupt_node", approve_plan_interrupt_node)
    builder.add_node("fetch_postings_node", fetch_postings_node)
    builder.add_node("normalize_and_dedupe_node", normalize_and_dedupe_node)
    builder.add_node("evaluate_posting_count_node", evaluate_posting_count_node)
    builder.add_node("broaden_search_node", broaden_search_node)
    builder.add_node("analyze_batch_node", analyze_batch_node)
    builder.add_node("merge_metrics_node", merge_metrics_node)
    builder.add_node("generate_brief_node", generate_brief_node)
    builder.add_node("format_outputs_node", format_outputs_node)

    # Deterministic entry edges
    builder.add_edge(START, "intake_node")
    builder.add_edge("intake_node", "validate_request_node")

    # Conditional edge 1: clear vs ambiguous
    builder.add_conditional_edges(
        "validate_request_node",
        route_after_validation,
        {
            "plan_search_node": "plan_search_node",
            "clarify_interrupt_node": "clarify_interrupt_node",
        },
    )

    builder.add_edge("clarify_interrupt_node", "resolve_request_node")
    builder.add_edge("resolve_request_node", "plan_search_node")

    # Conditional edge 2: optional plan approval pause vs direct fetch
    builder.add_conditional_edges(
        "plan_search_node",
        route_after_plan,
        {
            "approve_plan_interrupt_node": "approve_plan_interrupt_node",
            "fetch_postings_node": "fetch_postings_node",
        },
    )
    builder.add_edge("approve_plan_interrupt_node", "fetch_postings_node")

    # Fetch -> normalize/dedupe -> evaluate count
    builder.add_edge("fetch_postings_node", "normalize_and_dedupe_node")
    builder.add_edge("normalize_and_dedupe_node", "evaluate_posting_count_node")

    # Conditional edge 3 & 4 + parallel Send() fan-out
    builder.add_conditional_edges(
        "evaluate_posting_count_node",
        route_after_count_evaluation,
        ["broaden_search_node", "analyze_batch_node", "merge_metrics_node"],
    )

    # Retry loop back to fetch
    builder.add_edge("broaden_search_node", "fetch_postings_node")

    # Parallel batch fan-in -> metrics merge -> brief -> markdown -> END
    builder.add_edge("analyze_batch_node", "merge_metrics_node")
    builder.add_edge("merge_metrics_node", "generate_brief_node")
    builder.add_edge("generate_brief_node", "format_outputs_node")
    builder.add_edge("format_outputs_node", END)

    active_checkpointer = checkpointer or MemorySaver()
    active_store = store or InMemoryStore()
    return builder.compile(checkpointer=active_checkpointer, store=active_store)
