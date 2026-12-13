"""Modular LangGraph node implementations for the Talent Market Scout Agent."""

import json
import logging
import re
from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from app.config import get_settings
from app.graph.state import ScoutState
from app.prompts.batch_analyze import BATCH_ANALYZE_SYSTEM_PROMPT
from app.prompts.brief_writer import BRIEF_WRITER_SYSTEM_PROMPT
from app.prompts.clarify import CLARITY_SYSTEM_PROMPT, RESOLVE_REQUEST_SYSTEM_PROMPT
from app.prompts.search_plan import FETCH_TOOL_SYSTEM_PROMPT, SEARCH_PLAN_SYSTEM_PROMPT
from app.schemas.brief import MarketBrief
from app.schemas.posting import BatchAnalysis, BatchPostingExtraction, JobPosting
from app.schemas.request import ClarityCheck, HiringRequest, SearchPlan
from app.services.llm import get_llm, get_structured_llm
from app.services.markdown_renderer import render_brief_markdown
from app.services.normalizer import (
    COUNTRY_DEFAULT_CURRENCY,
    aggregate_market_metrics,
    deduplicate_postings,
)
from app.services.skills import canonicalize_skills, extract_skills_rule_based
from app.tools.adzuna_tool import search_jobs_adzuna

logger = logging.getLogger(__name__)

VAGUE_ANSWER_TOKENS = {
    "", "any", "anything", "not sure", "unsure", "doesn't matter", "doesnt matter",
    "no preference", "whatever", "up to you", "idk", "dont know", "don't know", "n/a", "na",
}

SENIORITY_MODIFIERS = re.compile(
    r"\b(junior|jr\.?|mid[-\s]?level|senior|sr\.?|staff|principal|lead|associate|intern|entry[-\s]?level)\b",
    re.IGNORECASE,
)


def _infer_currency_from_location(location: str, default_currency: str) -> str:
    loc = (location or "").lower()
    if any(tok in loc for tok in ("india", "bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune", "chennai")):
        return "INR"
    if any(tok in loc for tok in ("uk", "united kingdom", "london", "manchester", "edinburgh")):
        return "GBP"
    if any(tok in loc for tok in ("canada", "toronto", "vancouver", "montreal")):
        return "CAD"
    if any(tok in loc for tok in ("australia", "sydney", "melbourne")):
        return "AUD"
    if any(tok in loc for tok in ("germany", "berlin", "munich", "france", "paris", "netherlands", "amsterdam", "europe")):
        return "EUR"
    if "singapore" in loc:
        return "SGD"
    return default_currency.upper()


def intake_node(state: ScoutState, store: Optional[BaseStore] = None) -> dict[str, Any]:
    """Step 1: Validate initial hiring request, resolve currency preferences from Store, and initialize state."""
    settings = get_settings()
    raw_req = state["raw_request"]
    if isinstance(raw_req, dict):
        raw_req = HiringRequest(**raw_req)

    user_id = state.get("user_id") or raw_req.user_id or "default"
    notes: list[str] = []

    resolved_currency = raw_req.currency
    if store is not None:
        namespace = ("preferences", user_id)
        if resolved_currency:
            store.put(namespace, "currency", {"preferred_currency": resolved_currency})
            notes.append(f"Saved preferred currency '{resolved_currency}' to preference Store for user '{user_id}'.")
        else:
            saved = store.get(namespace, "currency")
            if saved and isinstance(saved.value, dict) and saved.value.get("preferred_currency"):
                resolved_currency = str(saved.value["preferred_currency"]).upper()
                notes.append(f"Loaded preferred currency '{resolved_currency}' from long-term preference Store.")

    if not resolved_currency:
        resolved_currency = _infer_currency_from_location(raw_req.location, settings.default_currency)
        notes.append(f"Target currency defaulted to '{resolved_currency}' based on request location/config.")

    initialized_req = raw_req.model_copy(update={"currency": resolved_currency, "user_id": user_id})

    return {
        "raw_request": initialized_req,
        "resolved_request": initialized_req,
        "user_id": user_id,
        "retry_count": 0,
        "postings": [],
        "raw_postings": [],
        "broadening_notes": [],
        "batches": [],
        "clarification_questions": [],
        "clarification_answers": {},
        "search_plan_approved": not initialized_req.enable_plan_approval,
        "execution_status": "intake_completed",
        "run_notes": notes,
    }


def validate_request_node(state: ScoutState) -> dict[str, Any]:
    """Step 2a: Use LLM structured output to decide if request is clear or needs 1-3 clarifying questions."""
    req = state["resolved_request"]
    structured_llm = get_structured_llm(ClarityCheck, temperature=0.0)

    user_prompt = (
        f"Role: {req.role}\n"
        f"Location: {req.location}\n"
        f"Seniority: {req.seniority or 'Not specified'}\n"
        f"Work mode: {req.work_mode or 'Not specified'}\n"
        f"Currency: {req.currency or 'Not specified'}"
    )

    try:
        result: ClarityCheck = structured_llm.invoke(
            [
                SystemMessage(content=CLARITY_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        questions = result.questions[:3] if not result.is_clear else []
        if not result.is_clear and not questions:
            questions = [
                f"Could you clarify the specific specialization or focus for '{req.role}'?",
                f"Should we search across all of '{req.location}' or focus on a specific city?",
            ]
        return {
            "is_clear": result.is_clear,
            "clarification_questions": questions,
            "execution_status": "validated_clear" if result.is_clear else "needs_clarification",
            "run_notes": [f"Request clarity check: is_clear={result.is_clear} ({result.reason})."],
        }
    except Exception as exc:
        logger.warning("Clarity check LLM failed; proceeding with heuristic check: %s", exc)
        # Safe deterministic fallback if LLM fails transiently
        generic_roles = {"engineer", "developer", "analyst", "manager", "consultant", "designer"}
        broad_locs = {"usa", "us", "united states", "india", "uk", "texas", "california", "europe"}
        ambiguous = (req.role.lower() in generic_roles) or (req.location.lower() in broad_locs)
        questions = []
        if ambiguous:
            if req.role.lower() in generic_roles:
                questions.append(f"Which specialization of '{req.role}' are you hiring for?")
            if req.location.lower() in broad_locs:
                questions.append(f"Are you targeting all of '{req.location}' or a specific city/metro?")
        return {
            "is_clear": not ambiguous,
            "clarification_questions": questions[:3],
            "execution_status": "validated_clear" if not ambiguous else "needs_clarification",
            "error_log": [f"Clarity LLM fallback triggered: {exc}"],
        }


def clarify_interrupt_node(state: ScoutState) -> dict[str, Any]:
    """Step 2b: Pause graph execution with LangGraph interrupt() and resume with user answers."""
    questions = state.get("clarification_questions", [])
    req = state["resolved_request"]

    # Genuinely pauses the StateGraph and persists state via checkpointer
    raw_resume = interrupt(
        {
            "type": "clarification",
            "role": req.role,
            "location": req.location,
            "questions": questions,
        }
    )

    normalized_answers: dict[str, str] = {}
    if isinstance(raw_resume, dict):
        # Accept either {"answers": {...}} or direct {question: answer} or {"0": "..."}
        source = raw_resume.get("answers", raw_resume) if isinstance(raw_resume.get("answers"), dict) else raw_resume
        for idx, question in enumerate(questions):
            val = source.get(question) or source.get(str(idx)) or source.get(f"q{idx + 1}") or ""
            normalized_answers[question] = str(val).strip()
        # Preserve any extra named keys if caller used custom labels
        for k, v in source.items():
            if k not in normalized_answers and not str(k).isdigit():
                normalized_answers[str(k)] = str(v).strip()
    elif isinstance(raw_resume, list):
        for idx, question in enumerate(questions):
            val = raw_resume[idx] if idx < len(raw_resume) else ""
            normalized_answers[question] = str(val).strip()
    else:
        first_q = questions[0] if questions else "clarification"
        normalized_answers[first_q] = str(raw_resume or "").strip()

    return {
        "clarification_answers": normalized_answers,
        "execution_status": "clarification_received",
    }


def resolve_request_node(state: ScoutState) -> dict[str, Any]:
    """Merge clarification answers (handling vague answers gracefully without re-looping)."""
    req = state["resolved_request"]
    answers = state.get("clarification_answers", {})
    if not answers:
        return {"execution_status": "request_resolved"}

    all_vague = all(ans.strip().lower() in VAGUE_ANSWER_TOKENS for ans in answers.values())
    notes: list[str] = []

    if all_vague:
        # Handle vague answers deterministically without asking again
        resolved_role = req.role
        if req.role.strip().lower() == "engineer":
            resolved_role = "Software Engineer"
            notes.append("User gave vague clarification answer; defaulted generic 'Engineer' to 'Software Engineer'.")
        else:
            notes.append("User gave vague clarification answer; kept original role/location parameters with broad search.")
        updated_req = req.model_copy(update={"role": resolved_role})
        return {
            "resolved_request": updated_req,
            "execution_status": "request_resolved",
            "run_notes": notes,
        }

    structured_llm = get_structured_llm(HiringRequest, temperature=0.0)
    qa_text = "\n".join(f"- Q: {q}\n  A: {a or '(no answer)'}" for q, a in answers.items())
    prompt = (
        f"Original request:\n{req.model_dump_json(indent=2)}\n\n"
        f"Clarification Q&A:\n{qa_text}\n\n"
        "Return the updated HiringRequest preserving user_id and enable_plan_approval."
    )

    try:
        updated: HiringRequest = structured_llm.invoke(
            [
                SystemMessage(content=RESOLVE_REQUEST_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
        # Preserve system-owned fields safely
        updated = updated.model_copy(
            update={
                "user_id": req.user_id,
                "enable_plan_approval": req.enable_plan_approval,
                "currency": updated.currency or req.currency,
            }
        )
        notes.append(f"Resolved hiring request after clarification: '{updated.role}' in '{updated.location}'.")
        return {
            "resolved_request": updated,
            "execution_status": "request_resolved",
            "run_notes": notes,
        }
    except Exception as exc:
        logger.warning("Resolve request LLM failed; applying deterministic merge: %s", exc)
        combined = " ".join(v for v in answers.values() if v and v.lower() not in VAGUE_ANSWER_TOKENS)
        updated = req.model_copy(update={"role": f"{req.role} ({combined})".strip() if combined else req.role})
        return {
            "resolved_request": updated,
            "execution_status": "request_resolved",
            "error_log": [f"Resolve request fallback triggered: {exc}"],
        }


def plan_search_node(state: ScoutState) -> dict[str, Any]:
    """Step 3a: Generate a structured SearchPlan for the resolved request."""
    req = state["resolved_request"]
    structured_llm = get_structured_llm(SearchPlan, temperature=0.0)

    prompt = (
        f"Role: {req.role}\n"
        f"Location: {req.location}\n"
        f"Seniority: {req.seniority or 'Any'}\n"
        f"Work mode: {req.work_mode or 'Any'}\n"
        f"Currency: {req.currency or 'USD'}"
    )

    try:
        plan: SearchPlan = structured_llm.invoke(
            [
                SystemMessage(content=SEARCH_PLAN_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
    except Exception as exc:
        logger.warning("SearchPlan LLM failed; using deterministic search plan: %s", exc)
        country = "in" if "bangalore" in req.location.lower() or "india" in req.location.lower() else "us"
        plan = SearchPlan(
            primary_role=req.role,
            title_variants=[req.role],
            location=req.location,
            country=country,
            seniority=req.seniority,
            work_mode=req.work_mode,
            max_days_old=30,
            target_postings=100,
            strategy="Fallback deterministic search plan due to LLM planning error.",
        )

    return {
        "search_plan": plan,
        "execution_status": "plan_created",
        "run_notes": [f"Search plan created: titles={plan.title_variants}, where='{plan.location}', country='{plan.country}'."],
    }


def approve_plan_interrupt_node(state: ScoutState) -> dict[str, Any]:
    """Optional Recommended HITL Pause #2: Let user review/edit the SearchPlan before fetching."""
    plan = state["search_plan"]
    resume_payload = interrupt(
        {
            "type": "plan_approval",
            "search_plan": plan.model_dump(),
        }
    )

    updated_plan = plan
    note = "Search plan approved as proposed."
    if isinstance(resume_payload, dict):
        edited = resume_payload.get("search_plan")
        if isinstance(edited, dict):
            try:
                updated_plan = SearchPlan(**{**plan.model_dump(), **edited})
                note = f"User edited search plan before execution: titles={updated_plan.title_variants}, where='{updated_plan.location}'."
            except Exception as exc:
                note = f"Ignored invalid search plan edit ({exc}); kept original plan."

    return {
        "search_plan": updated_plan,
        "search_plan_approved": True,
        "execution_status": "plan_approved",
        "run_notes": [note],
    }


def fetch_postings_node(state: ScoutState) -> dict[str, Any]:
    """Step 3b: Bind search_jobs_adzuna @tool to LLM and run bounded tool-calling loop."""
    plan = state["search_plan"]
    retry_count = state.get("retry_count", 0)
    llm = get_llm(temperature=0.0)
    llm_with_tools = llm.bind_tools([search_jobs_adzuna])

    plan_msg = (
        f"Search pass #{retry_count + 1} (broadening retries used so far: {retry_count}).\n"
        f"SearchPlan JSON:\n{plan.model_dump_json(indent=2)}\n\n"
        "Use search_jobs_adzuna to fetch real postings matching this plan."
    )
    messages: list[Any] = [
        SystemMessage(content=FETCH_TOOL_SYSTEM_PROMPT),
        HumanMessage(content=plan_msg),
    ]

    collected_raw: list[dict[str, Any]] = []
    queries_ran: list[str] = []
    warnings: list[str] = []

    max_turns = 4
    max_tool_calls = 8
    tool_calls_executed = 0

    for _ in range(max_turns):
        try:
            ai_msg = llm_with_tools.invoke(messages)
        except Exception as exc:
            if collected_raw and "thought_signature" in str(exc):
                logger.info("Stopping multi-turn tool loop cleanly after Turn 1 (%d postings fetched).", len(collected_raw))
            else:
                warnings.append(f"Tool-calling LLM turn failed: {exc}")
            break

        messages.append(ai_msg)
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        if not tool_calls:
            break

        for tc in tool_calls:
            if tool_calls_executed >= max_tool_calls:
                warnings.append(f"Reached max tool calls per search pass ({max_tool_calls}).")
                break
            tool_calls_executed += 1
            args = tc.get("args", {})
            q_label = (
                f"what='{args.get('what', '')}' where='{args.get('where', '')}' "
                f"country={args.get('country', plan.country)} page={args.get('page', 1)} "
                f"max_days_old={args.get('max_days_old', plan.max_days_old)}"
            )
            queries_ran.append(q_label)

            raw_result_str = search_jobs_adzuna.invoke(args)
            try:
                parsed = json.loads(raw_result_str)
            except ValueError:
                parsed = {"ok": False, "error": "invalid_tool_json", "message": raw_result_str[:200], "postings": []}

            if parsed.get("ok"):
                batch = parsed.get("postings") or []
                collected_raw.extend(batch)
                compact_summary = {
                    "ok": True,
                    "total_available": parsed.get("total_available", len(batch)),
                    "returned_count": len(batch),
                    "sample_titles": [p.get("title", "") for p in batch[:5]],
                }
            else:
                err_msg = f"Adzuna query ({q_label}) returned error [{parsed.get('error')}]: {parsed.get('message')}"
                warnings.append(err_msg)
                compact_summary = {
                    "ok": False,
                    "error": parsed.get("error"),
                    "message": parsed.get("message"),
                }

            messages.append(
                ToolMessage(
                    content=json.dumps(compact_summary),
                    tool_call_id=tc.get("id", f"call_{tool_calls_executed}"),
                )
            )

        if tool_calls_executed >= max_tool_calls:
            break

    # Safety fallback if LLM emitted zero tool calls despite instructions
    if tool_calls_executed == 0:
        fallback_args = {
            "what": plan.title_variants[0] if plan.title_variants else plan.primary_role,
            "where": plan.location,
            "country": plan.country,
            "page": 1,
            "results_per_page": 50,
            "max_days_old": plan.max_days_old,
        }
        queries_ran.append(f"fallback_direct_call: what='{fallback_args['what']}' where='{fallback_args['where']}'")
        try:
            parsed = json.loads(search_jobs_adzuna.invoke(fallback_args))
            if parsed.get("ok"):
                collected_raw.extend(parsed.get("postings") or [])
            else:
                warnings.append(f"Fallback Adzuna call failed: {parsed.get('message')}")
        except Exception as exc:
            warnings.append(f"Fallback Adzuna tool execution failed: {exc}")

    return {
        "raw_postings": collected_raw,
        "search_history": queries_ran,
        "error_log": warnings,
        "execution_status": "fetched_postings",
    }


def normalize_and_dedupe_node(state: ScoutState) -> dict[str, Any]:
    """Step 3c: Normalize postings, standardize salaries/dates, and deduplicate without losing prior retries."""
    existing = state.get("postings", [])
    incoming = state.get("raw_postings", [])
    req = state["resolved_request"]
    plan = state["search_plan"]

    target_currency = req.currency or COUNTRY_DEFAULT_CURRENCY.get(plan.country, "USD")
    deduped, fx_notes = deduplicate_postings(existing, incoming, target_currency=target_currency)

    notes = [
        f"Deduplication pass: {len(incoming)} raw fetched -> {len(deduped)} total unique postings accumulated."
    ]
    notes.extend(fx_notes)

    return {
        "postings": deduped,
        "raw_postings": [],
        "execution_status": "normalized_and_deduped",
        "run_notes": notes,
    }


def evaluate_posting_count_node(state: ScoutState) -> dict[str, Any]:
    """Step 3d: Prepare batches if proceeding, or annotate insufficient count for routing."""
    settings = get_settings()
    postings = state.get("postings", [])
    retry_count = state.get("retry_count", 0)
    enough = len(postings) >= settings.min_postings_threshold

    if enough or retry_count >= settings.max_search_retries:
        batch_size = settings.batch_size
        batches = [postings[i : i + batch_size] for i in range(0, len(postings), batch_size)] if postings else []
        status = "ready_for_analysis" if postings else "no_postings_found"
        notes = []
        if not enough and retry_count >= settings.max_search_retries:
            notes.append(
                f"Reached maximum {settings.max_search_retries} search broadening retries with {len(postings)} unique postings; proceeding with available sample."
            )
        return {
            "batches": batches,
            "execution_status": status,
            "run_notes": notes,
        }

    return {
        "execution_status": "insufficient_postings",
    }


def broaden_search_node(state: ScoutState) -> dict[str, Any]:
    """Step 3e: Broaden SearchPlan parameters (max 2 retries: 1=title/date, 2=geography)."""
    plan = state["search_plan"]
    current_retry = state.get("retry_count", 0)
    next_retry = current_retry + 1
    broadening_notes = list(state.get("broadening_notes", []))

    if next_retry == 1:
        # Retry 1: Relax seniority modifiers and extend date range
        stripped_primary = SENIORITY_MODIFIERS.sub("", plan.primary_role).strip() or plan.primary_role
        relaxed_variants = []
        for variant in [stripped_primary, *plan.title_variants]:
            cleaned = SENIORITY_MODIFIERS.sub("", variant).strip() or variant
            if cleaned and cleaned not in relaxed_variants:
                relaxed_variants.append(cleaned)
        if plan.primary_role not in relaxed_variants:
            relaxed_variants.append(plan.primary_role)

        new_days = max(plan.max_days_old, 60)
        updated_plan = plan.model_copy(
            update={
                "primary_role": stripped_primary,
                "title_variants": relaxed_variants[:4],
                "seniority": None,
                "max_days_old": new_days,
            }
        )
        msg = f"Retry 1: Broadened titles to {updated_plan.title_variants} (removed seniority filter) and extended recency window to {new_days} days."
    else:
        # Retry 2: Broaden geography (City, State -> State, or City -> Country-wide)
        loc = plan.location.strip()
        if "," in loc:
            broader_loc = loc.split(",")[-1].strip()
        elif loc:
            broader_loc = ""
        else:
            broader_loc = ""

        new_days = max(plan.max_days_old, 90)
        updated_plan = plan.model_copy(
            update={
                "location": broader_loc,
                "max_days_old": new_days,
            }
        )
        geo_label = broader_loc or f"country-wide ({plan.country.upper()})"
        msg = f"Retry 2: Broadened geography from '{loc}' to '{geo_label}' and extended window to {new_days} days."

    broadening_notes.append(msg)
    return {
        "search_plan": updated_plan,
        "retry_count": next_retry,
        "broadening_notes": broadening_notes,
        "execution_status": f"broadening_retry_{next_retry}",
        "run_notes": [msg],
    }


def analyze_batch_node(state: dict[str, Any]) -> dict[str, Any]:
    """Step 4a: Analyze one batch of postings (invoked in parallel via LangGraph Send API)."""
    batch: list[JobPosting] = state.get("batch", [])
    batch_index: int = state.get("batch_index", 0)
    target_role: str = state.get("target_role", "")

    if not batch:
        return {"batch_analyses": [BatchAnalysis(batch_index=batch_index, items=[])]}

    compact_items = [
        {
            "job_id": p.job_id,
            "title": p.title,
            "company": p.company,
            "location": p.location,
            "description_excerpt": (p.description or "")[:1000],
        }
        for p in batch
    ]

    structured_llm = get_structured_llm(BatchAnalysis, temperature=0.0)
    prompt = (
        f"Target Role: {target_role}\n"
        f"Batch Index: {batch_index}\n"
        f"Postings ({len(compact_items)} items):\n"
        f"{json.dumps(compact_items, ensure_ascii=False)}"
    )

    try:
        analysis: BatchAnalysis = structured_llm.invoke(
            [
                SystemMessage(content=BATCH_ANALYZE_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
        # Canonicalize skills per posting right away
        cleaned_items = [
            BatchPostingExtraction(
                job_id=item.job_id,
                is_relevant=item.is_relevant,
                relevance_reason=item.relevance_reason,
                skills=canonicalize_skills(item.skills),
            )
            for item in analysis.items
        ]
        return {
            "batch_analyses": [
                BatchAnalysis(batch_index=batch_index, items=cleaned_items, warnings=analysis.warnings)
            ]
        }
    except Exception as exc:
        logger.warning("Batch %d LLM analysis failed; using deterministic skill fallback: %s", batch_index, exc)
        fallback_items = [
            BatchPostingExtraction(
                job_id=p.job_id,
                is_relevant=True,
                relevance_reason="Fallback extraction after batch LLM error",
                skills=extract_skills_rule_based(f"{p.title} {p.description}"),
            )
            for p in batch
        ]
        return {
            "batch_analyses": [
                BatchAnalysis(
                    batch_index=batch_index,
                    items=fallback_items,
                    warnings=[f"Batch {batch_index} fell back to deterministic skill extractor: {exc}"],
                )
            ],
            "error_log": [f"Batch {batch_index} LLM failed: {exc}"],
        }


def merge_metrics_node(state: ScoutState) -> dict[str, Any]:
    """Step 4b: Deterministically merge batch analyses and compute exact Demand, Pay, and Skills metrics."""
    postings = state.get("postings", [])
    batch_analyses = state.get("batch_analyses", [])
    req = state["resolved_request"]
    plan = state["search_plan"]
    target_currency = req.currency or COUNTRY_DEFAULT_CURRENCY.get(plan.country, "USD")

    fx_notes = [note for note in state.get("run_notes", []) if note.startswith("Converted ")]
    metrics = aggregate_market_metrics(
        postings=postings,
        batch_analyses=batch_analyses,
        target_currency=target_currency,
        fx_notes=sorted(set(fx_notes)),
    )

    batch_warnings: list[str] = []
    for ba in batch_analyses:
        batch_warnings.extend(ba.warnings)

    return {
        "aggregated_metrics": metrics,
        "error_log": batch_warnings,
        "execution_status": "metrics_aggregated",
    }


def generate_brief_node(state: ScoutState) -> dict[str, Any]:
    """Step 5a: Generate structured MarketBrief using Pydantic structured output."""
    req = state["resolved_request"]
    metrics = state["aggregated_metrics"]
    questions = state.get("clarification_questions", [])
    answers = state.get("clarification_answers", {})
    queries = state.get("search_history", [])
    retries_used = state.get("retry_count", 0)
    api_warnings = state.get("error_log", [])
    assumptions = state.get("run_notes", [])

    salary_limitations: list[str] = []
    if metrics.relevant_postings_count == 0:
        salary_limitations.append("Zero relevant postings were available to compute salary statistics.")
    elif metrics.disclosed_salary_count == 0:
        salary_limitations.append("None of the relevant postings disclosed explicit non-predicted compensation.")
    elif metrics.salary_disclosure_pct < 30.0:
        salary_limitations.append(
            f"Only {metrics.salary_disclosure_pct}% ({metrics.disclosed_salary_count}/{metrics.relevant_postings_count}) "
            "of postings disclosed explicit pay; salary bands reflect a partial sample."
        )
    if metrics.predicted_salary_count > 0:
        salary_limitations.append(
            f"Excluded {metrics.predicted_salary_count} Adzuna-predicted salary estimate(s) from disclosed pay statistics."
        )
    for reason, cnt in metrics.excluded_salary_reasons.items():
        if reason != "missing":
            salary_limitations.append(f"Excluded {cnt} salary record(s) due to '{reason}'.")
    salary_limitations.extend(metrics.fx_rate_notes)

    structured_llm = get_structured_llm(MarketBrief, temperature=0.1)
    context_payload = {
        "role_title": req.role,
        "location": req.location,
        "seniority": req.seniority,
        "work_mode": req.work_mode,
        "metrics": metrics.model_dump(),
        "run_audit": {
            "questions_asked": questions,
            "answers_given": answers,
            "search_queries_used": queries,
            "postings_fetched_unique": metrics.total_fetched_unique,
            "postings_analysed": metrics.relevant_postings_count,
            "retries_used": retries_used,
            "assumptions": assumptions,
            "api_warnings": api_warnings,
            "salary_data_limitations": salary_limitations,
        },
    }

    try:
        brief: MarketBrief = structured_llm.invoke(
            [
                SystemMessage(content=BRIEF_WRITER_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        "Generate the structured MarketBrief strictly grounded in these verified metrics and run audit:\n"
                        f"{json.dumps(context_payload, ensure_ascii=False, indent=2)}"
                    )
                ),
            ]
        )
    except Exception as exc:
        logger.warning("Brief writer LLM failed; building deterministic fallback brief: %s", exc)
        api_warnings = [*api_warnings, f"Brief writer LLM fallback triggered: {exc}"]
        from app.schemas.brief import HiringOutlook, MarketInsight, MarketRecommendations, RunNotes

        conf = "High" if metrics.relevant_postings_count >= 30 else ("Medium" if metrics.relevant_postings_count >= 10 else "Low")
        top_skills = [s.skill for s in metrics.top_skills[:5]]
        sal_band = (
            f"{metrics.target_currency} {metrics.p25_salary:,.0f} - {metrics.p75_salary:,.0f} / year "
            f"(median {metrics.median_salary:,.0f})"
            if metrics.p25_salary and metrics.p75_salary and metrics.median_salary
            else "Insufficient disclosed salary data"
        )
        brief = MarketBrief(
            role_title=req.role,
            location=req.location,
            summary=(
                f"Collected {metrics.relevant_postings_count} relevant posting(s) for {req.role} in {req.location}. "
                f"Pay is disclosed in {metrics.salary_disclosure_pct}% of postings."
            ),
            insights=[
                MarketInsight(
                    category="Demand",
                    finding=f"Found {metrics.relevant_postings_count} unique relevant postings across {len(metrics.top_employers)} top employers.",
                    confidence=conf,
                    evidence_count=metrics.relevant_postings_count,
                    justification=f"Based on {metrics.relevant_postings_count} unique relevant postings.",
                )
            ],
            recommendations=MarketRecommendations(
                suggested_title=req.role,
                recommended_salary_band=sal_band,
                top_skills_to_lead_with=top_skills,
                reasoning="Derived directly from deterministic posting, salary, and skill counts.",
            ),
            hiring_outlook=HiringOutlook(
                rating="Competitive" if metrics.relevant_postings_count >= 10 else "Hard to fill",
                reason="Deterministic fallback outlook based on observed posting volume.",
            ),
            run_notes=RunNotes(),
        )

    # Enforce ground-truth audit counts and confidence ceiling deterministically
    brief.role_title = req.role
    brief.location = req.location
    brief.run_notes.questions_asked = questions
    brief.run_notes.answers_given = answers
    brief.run_notes.search_queries_used = queries
    brief.run_notes.postings_fetched = metrics.total_fetched_unique
    brief.run_notes.postings_analysed = metrics.relevant_postings_count
    brief.run_notes.retries_used = retries_used
    brief.run_notes.assumptions = list(dict.fromkeys([*assumptions, *brief.run_notes.assumptions]))
    brief.run_notes.api_warnings = list(dict.fromkeys([*api_warnings, *brief.run_notes.api_warnings]))
    brief.run_notes.salary_data_limitations = list(
        dict.fromkeys([*salary_limitations, *brief.run_notes.salary_data_limitations])
    )

    # Never allow High confidence when backing evidence is thin
    for insight in brief.insights:
        if insight.evidence_count < 10 and insight.confidence == "High":
            insight.confidence = "Low"
            insight.caveat = insight.caveat or "Downgraded to Low confidence due to fewer than 10 supporting postings."
        elif insight.evidence_count < 30 and insight.confidence == "High" and insight.category != "Compensation":
            insight.confidence = "Medium"
            insight.caveat = insight.caveat or "Downgraded to Medium confidence (10-29 supporting postings)."

    return {
        "market_brief": brief,
        "execution_status": "brief_generated",
    }


def format_outputs_node(state: ScoutState) -> dict[str, Any]:
    """Step 5b: Deterministically render Markdown from the validated MarketBrief Pydantic model."""
    brief = state["market_brief"]
    md = render_brief_markdown(brief)
    return {
        "brief_markdown": md,
        "execution_status": "completed",
    }
