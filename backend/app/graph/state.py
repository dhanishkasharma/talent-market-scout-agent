"""LangGraph typed state schema for the Talent Market Scout Agent."""

import operator
from typing import Annotated, Any, Optional, TypedDict

from app.schemas.brief import MarketBrief
from app.schemas.posting import BatchAnalysis, JobPosting, MarketMetrics
from app.schemas.request import HiringRequest, SearchPlan


class ScoutState(TypedDict, total=False):
    """Explicit typed graph state passed and checkpointed across every node.

    Fields use `Annotated[list[...], operator.add]` only where parallel branches
    (such as `Send` batch analysis) or cumulative audit logs append items cleanly
    without overwriting sibling updates.
    """

    # --- Request & Thread Identity ---
    raw_request: HiringRequest
    thread_id: str
    user_id: str
    execution_status: str

    # --- Step 2: Request Validation & HITL Clarification ---
    is_clear: bool
    clarification_questions: list[str]
    clarification_answers: dict[str, str]
    resolved_request: HiringRequest

    # --- Step 3: Search Planning & Recommended Plan Approval ---
    search_plan: SearchPlan
    search_plan_approved: bool

    # --- Step 3b: Job Fetching, Deduplication & Retry Loop ---
    raw_postings: list[dict[str, Any]]
    postings: list[JobPosting]
    retry_count: int
    broadening_notes: list[str]
    search_history: Annotated[list[str], operator.add]

    # --- Step 4: Batch Analysis (>200 postings) & Deterministic Aggregation ---
    batches: list[list[JobPosting]]
    batch_analyses: Annotated[list[BatchAnalysis], operator.add]
    aggregated_metrics: MarketMetrics

    # --- Step 5: Final Structured Output ---
    market_brief: MarketBrief
    brief_markdown: str

    # --- Audit Trail & Error Resilience ---
    run_notes: Annotated[list[str], operator.add]
    error_log: Annotated[list[str], operator.add]
