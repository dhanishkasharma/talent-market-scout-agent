# Interview Preparation Guide — Joveo Talent Market Scout Agent

Use this reference to explain every component of your codebase clearly in the live interview.

## 1. LangGraph `StateGraph` & `TypedDict` (`backend/app/graph/state.py`, `workflow.py`)
- **What it is**: A state machine where each node is a Python function taking `ScoutState` and returning a partial dict update.
- **Why `TypedDict` + Pydantic**: `TypedDict` gives LangGraph field-level keys and `Annotated[..., operator.add]` reducers (needed so parallel `Send` nodes append to `batch_analyses` instead of overwriting each other), while Pydantic validates complex nested objects (`HiringRequest`, `SearchPlan`, `MarketBrief`).

## 2. Nodes vs. Conditional Edges (`nodes.py`, `edges.py`)
- **Nodes** do work (call LLM, call tools, dedupe, compute stats).
- **Conditional edges** inspect state and decide where to route next:
  - `route_after_validation`: `"plan_search_node"` if clear, `"clarify_interrupt_node"` if ambiguous.
  - `route_after_plan`: optional `"approve_plan_interrupt_node"` if enabled, else `"fetch_postings_node"`.
  - `route_after_count_evaluation`: `"broaden_search_node"` if `< 15` postings and `retry_count < 2`; `"merge_metrics_node"` if `0` postings; otherwise `[Send("analyze_batch_node", ...)]`.

## 3. `interrupt()`, `Command(resume=...)`, `MemorySaver`, & `thread_id` (`nodes.py`, `runner.py`)
- When `clarify_interrupt_node` calls `interrupt(payload)`, LangGraph halts execution and saves the exact state snapshot into `MemorySaver` under `{"configurable": {"thread_id": thread_id}}`.
- Resuming calls `graph.invoke(Command(resume=user_answers), config=...)` with the **same `thread_id`**. `interrupt()` returns `user_answers`, and execution continues from `clarify_interrupt_node -> resolve_request_node` without re-running `intake_node`.
- **Limitation to mention honestly**: `MemorySaver` lives in RAM; restarting the server clears active threads. In production, we swap it for `PostgresSaver`.

## 4. LangChain `@tool` & `bind_tools()` (`tools/adzuna_tool.py`, `nodes.py`)
- `search_jobs_adzuna` is decorated with `@tool`, giving the LLM typed arguments (`what`, `where`, `country`, `page`, `results_per_page`, `max_days_old`, `sort_by`) and a docstring.
- `llm.bind_tools([search_jobs_adzuna])` passes the tool JSON schema to the LLM so the model chooses queries and pagination inside a bounded loop (max 4 turns / 8 tool calls per pass).

## 5. Batch Processing (>200 Postings) & `Send` API (`edges.py`, `nodes.py`)
- Placing 200+ full job descriptions in one prompt degrades accuracy and risks context overflow.
- `evaluate_posting_count_node` splits postings into batches of 40. `route_after_count_evaluation` emits a list of `Send("analyze_batch_node", {...})` objects so LangGraph runs batches in parallel and reduces them via `operator.add` into `batch_analyses`.

## 6. Deterministic Math vs. LLM Synthesis (`services/normalizer.py`, `skills.py`)
- **LLMs never compute medians or percentiles.** Python deduplicates postings (3 tiers), normalizes explicit hourly/monthly/annual pay into one currency, and computes exact P25, median, and P75.
- Skill synonyms (`"Postgres"` → `"PostgreSQL"`) are merged both by prompt and by `SKILL_SYNONYMS`, then counted strictly **once per posting** using a `set`.

## 7. Common Interview Questions & Crisp Answers
- **Q: What happens if the user replies `"any"` to your clarifying questions?**
  - *A*: `resolve_request_node` detects vague tokens (`"any"`, `"not sure"`, etc.), avoids re-interrupting (preventing infinite loops), picks a sensible default (e.g., `"Software Engineer"`), and logs the assumption in `run_notes`.
- **Q: How do you guarantee the brief doesn't hallucinate numbers or confidence?**
  - *A*: `MarketBrief` is generated via `llm.with_structured_output(MarketBrief)` fed strictly with deterministic `MarketMetrics`, and `generate_brief_node` programmatically overwrites `run_notes` counts and enforces confidence ceilings (`<10` postings cannot be `High`).
- **Q: What if Adzuna rate-limits or goes down?**
  - *A*: `execute_adzuna_search` uses 15s timeouts and up to 3 attempts with exponential backoff on HTTP 429/5xx, returning structured error payloads logged to `error_log` so the graph still finishes with an honest low-confidence brief instead of crashing.
