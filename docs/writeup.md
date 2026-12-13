# Talent Market Scout Agent — Technical Write-Up

## 1. System Architecture & LangGraph State
The agent is built as an explicit **LangGraph `StateGraph`** (`backend/app/graph/workflow.py`) backed by a typed `ScoutState` (`TypedDict` + Pydantic v2 sub-models in `backend/app/graph/state.py`). Rather than running a single monolithic prompt, control flow is separated into focused nodes and conditional edges:
- **LLM Reasoning & Extraction**: Request clarity evaluation (`ClarityCheck`), search strategy drafting (`SearchPlan`), model-driven Adzuna `@tool` invocation (`llm.bind_tools([search_jobs_adzuna])`), per-posting relevance & skill extraction (`BatchAnalysis`), and structured `MarketBrief` synthesis (`llm.with_structured_output(MarketBrief)` with `.with_retry()` and optional fallback provider).
- **Deterministic Computation (Python)**: 3-tier deduplication (job ID, canonical URL, and title+company+location+description fingerprint), conservative salary period/FX normalization, exact linear-interpolated P25/median/P75 percentiles, and once-per-posting canonical skill counting.

For runs exceeding 200 postings, `evaluate_posting_count_node` chunks postings into batches of 40 and `route_after_count_evaluation` fans them out in parallel via LangGraph's **`Send` API** into `analyze_batch_node`, merging results cleanly via an `operator.add` reducer on `batch_analyses`.

## 2. Human-in-the-Loop Clarification & Resumption
Human-in-the-loop (HITL) uses LangGraph's native `interrupt()` and `Command(resume=...)` backed by a `MemorySaver` checkpointer:
1. `validate_request_node` classifies whether a request is actionable (e.g., `"Data Analyst, Bangalore"` → `is_clear=True`, skips directly to `plan_search_node`) or underspecified (e.g., `"Engineer, Texas"` → `is_clear=False`, generates 1–3 targeted questions).
2. `clarify_interrupt_node` calls `interrupt(payload)`, freezing execution and persisting the full graph snapshot under `thread_id`.
3. When the user submits answers via the React UI, CLI, or FastAPI `/resume`, `runner.resume_run(thread_id, answers)` invokes `graph.invoke(Command(resume=answers), config={"configurable": {"thread_id": thread_id}})`, resuming from `clarify_interrupt_node` without re-running `intake_node` or `validate_request_node`.
4. An optional second HITL pause (`approve_plan_interrupt_node`) lets recruiters inspect or edit the `SearchPlan` before querying Adzuna, and `InMemoryStore` remembers preferred currency per `user_id` across runs.

## 3. Failure Modes, Retries & Limitations
- **Vague Clarifications**: If a user answers `"not sure"` or `"any"`, `resolve_request_node` detects vague tokens, applies a documented default (e.g., `"Software Engineer"`), records the assumption in `run_notes`, and proceeds without looping.
- **Messy or Missing Compensation**: Unlabelled low numbers without an explicit period cue are excluded (`unknown_period`) rather than guessed, and `salary_is_predicted` estimates are separated from disclosed pay. This trades sample size for honesty, surfaced via `salary_disclosure_pct` and confidence ceilings.
- **Sparse Markets & API Errors**: HTTP 429s, 5xxs, and timeouts use bounded exponential backoff; if unique postings are `< 15`, `broaden_search_node` runs at most twice (Retry 1 relaxes seniority & widens dates; Retry 2 expands geography), then continues with `Low` confidence even on 0 postings.
- **Process-Scoped Memory**: `MemorySaver` and `InMemoryStore` live in RAM; restarting the backend clears active threads.

## 4. Implemented Now vs. Future Work
- **Implemented:** Complete 14-node LangGraph `StateGraph`, HITL `interrupt()`/`Command(resume=...)`, Adzuna `@tool` integration, deterministic analytics, `Send` parallel batching, React + Recharts UI, FastAPI + CLI, and 17 offline `pytest` tests.
- **What's Next:** Swap `MemorySaver` for `AsyncPostgresSaver` for durable cloud checkpoints, integrate a live FX rate feed, add secondary job-board tools, and segment pay bands by seniority tier.
