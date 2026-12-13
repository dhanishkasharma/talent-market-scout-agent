# 2:30 Demo Walkthrough — Word-for-Word Script

## Setup Before Recording
1. Terminal 1: `.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --port 8000`
2. Terminal 2: `cd frontend; npm run dev`
3. Browser open at `http://localhost:5173` (clean tab, zoomed to 100%).
4. VS Code / Editor open with tabs ready:
   - `backend/app/graph/workflow.py`
   - `backend/app/graph/state.py`
   - `backend/app/graph/edges.py`
   - `backend/app/tools/adzuna_tool.py`
   - `backend/app/services/normalizer.py`

---

## 0:00 – 0:25 | Hook & Architecture Overview
*(Start on `workflow.py` and `state.py`)*

> "Hi, I'm Dhanishka. I built the **Talent Market Scout Agent** using **LangGraph, LangChain, FastAPI, and React** to turn a hiring request into an evidence-backed market brief.
>
> Instead of a single prompt, I designed an explicit `StateGraph` with a typed `ScoutState` schema. Every routing decision—whether to pause for clarification, broaden a sparse search, or fan out across batches—lives in conditional edges, and state is persisted with `MemorySaver`."

---

## 0:25 – 1:05 | Live Demo #1 — Clear Request (`Data Analyst, Bangalore`)
*(Switch to Browser at `http://localhost:5173`)*

> "Let's test a **clear request** first: **Data Analyst** in **Bangalore**.
>
> *(Click **Start Market Analysis**)*
>
> Because both the role discipline and city are specific, `validate_request_node` marks `is_clear = True`, and the conditional edge skips the clarification pause completely.
>
> Behind the scenes, the LLM calls our `search_jobs_adzuna` `@tool` via `bind_tools`, Python deduplicates the postings and computes exact compensation percentiles and once-per-posting skill counts, and `with_structured_output(MarketBrief)` generates the brief.
>
> Here's the result: we see the Hiring Outlook badge, exact relevant posting count, pay disclosure rate, median and P25–P75 annual band in INR, confidence-tagged insights with evidence counts, and Recharts visualizations for top skills and hiring employers."

---

## 1:05 – 1:55 | Live Demo #2 — Ambiguous Request & HITL Pause (`Engineer, Texas`)
*(Reset/enter `Engineer` in `Texas`, click **Start Market Analysis**)*

> "Now let's test an **ambiguous request**: **Engineer** in **Texas**.
>
> *(Point to the yellow `ClarifyCard` and `thread_id` badge)*
>
> 'Engineer' could mean software, civil, or mechanical, and 'Texas' is an entire state. So `clarify_interrupt_node` calls LangGraph's `interrupt()`, freezing execution and checkpointing state under this `thread_id`.
>
> *(Type `"Software Engineering"` and `"Austin, TX"`, click **Submit Answers & Resume**)*
>
> When I submit these answers, FastAPI calls `Command(resume=answers)` with the **exact same `thread_id`**. The graph resumes from the paused node without restarting, fetches real Austin postings, and builds the brief—recording our Q&A and any salary limitations right in the Run Notes."

---

## 1:55 – 2:35 | Key Engineering Decisions & Exports
*(Click **Download Markdown** or **Download JSON**, then briefly show `edges.py`, `normalizer.py`, and `pytest` output)*

> "Both JSON and Markdown exports are rendered deterministically from the same validated Pydantic `MarketBrief` model so they never drift.
>
> Three engineering decisions I'm especially proud of:
> 1. **Deterministic math over LLM math:** Python handles 3-tier deduplication, hourly-to-annual conversion, and P25/median/P75 percentiles so every number traces back to real postings.
> 2. **Bounded retries & >200 batching:** Insufficient results trigger at most two broadening retries, and >200 postings are chunked into batches of 40 and analyzed in parallel using LangGraph's `Send` API.
> 3. **Resilience:** Vague answers like 'not sure' don't loop, API 429s use exponential backoff, and all 17 `pytest` tests pass. Thank you!"
