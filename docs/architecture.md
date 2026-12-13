# Architecture Deep-Dive

## Core Design Principles
1. **Explicit Graph Control Flow**: Routing decisions (`clear` vs. `ambiguous`, `plan approval` vs. `direct`, `broaden` vs. `analyze`) live in conditional edges (`backend/app/graph/edges.py`), not hidden inside prompt chains.
2. **Hybrid Intelligence**: LLMs handle ambiguity, tool selection, skill extraction, and narrative synthesis; deterministic Python handles deduplication, FX/period conversion, percentiles, and audit metrics.
3. **Auditability First**: Every `JobPosting` retains `raw_source` fields, and `MarketBrief.run_notes` programmatically locks `postings_fetched`, `postings_analysed`, `retries_used`, and Q&A records to state ground truth.

## State Reducers
- `batch_analyses: Annotated[list[BatchAnalysis], operator.add]` — Enables parallel `Send("analyze_batch_node", ...)` branches to append batch extractions concurrently without race conditions.
- `search_history`, `run_notes`, `error_log` — Use `operator.add` so retries and parallel nodes append audit entries without clobbering earlier passes.
- `postings: list[JobPosting]` — Replaced cleanly by `normalize_and_dedupe_node`, which merges `existing + incoming_raw` across retries so earlier unique postings are never lost.
