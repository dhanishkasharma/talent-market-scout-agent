# 2–3 Minute Demo Walkthrough Plan & Narration Script

## Recording Checklist (Before You Hit Record)
- Terminal 1 running backend: `.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --port 8000`
- Terminal 2 running frontend: `cd frontend; npm run dev`
- Browser open to `http://localhost:5173`
- Editor open with `backend/app/graph/workflow.py`, `backend/app/graph/state.py`, `backend/app/graph/nodes.py`, and `backend/app/tools/adzuna_tool.py`

---

## Screen-Recording Sequence & Narration (2:30–3:00 total)

### 1. Application Overview (0:00 – 0:25)
- **Show:** Browser at `http://localhost:5173` (`IntakeForm` + health badges).
- **Say:** *"Hi, this is the Talent Market Scout Agent built with LangGraph, LangChain, FastAPI, and React. It turns a hiring request into an evidence-backed market brief—covering open volume, compensation bands, top skills, and hiring outlook."*

### 2. Architecture & LangGraph Workflow (0:25 – 0:55)
- **Show:** `backend/app/graph/workflow.py` and `backend/app/graph/state.py`.
- **Say:** *"The core is an explicit LangGraph StateGraph with a typed `ScoutState`. Conditional edges route clear requests straight to search planning, pause ambiguous requests via `interrupt()`, cap search broadening at two retries, and fan out >200 postings across parallel batches using LangGraph's `Send` API."*

### 3. Clear User Request (`"Data Analyst, Bangalore"`) (0:55 – 1:25)
- **Show:** Enter Role = `Data Analyst`, Location = `Bangalore`, click **Start Market Analysis**.
- **Say:** *"Because 'Data Analyst, Bangalore' has both a specific discipline and city, `validate_request_node` marks it clear and skips the clarification pause completely."*

### 4. Job Retrieval, Analysis & Final Report (1:25 – 1:55)
- **Show:** Completed `BriefViewer` dashboard (KPI strip, Hiring Outlook badge, confidence-tagged insights, Recharts skill & employer charts).
- **Say:** *"The LLM calls our Adzuna `@tool` via `bind_tools`, Python deduplicates postings and computes exact P25/median/P75 percentiles and once-per-posting skill counts, and `with_structured_output(MarketBrief)` produces the brief with confidence tags and run notes."*

### 5. Ambiguous Request & HITL Clarification (`"Engineer, Texas"`) (1:55 – 2:30)
- **Show:** Enter Role = `Engineer`, Location = `Texas`, click **Start Market Analysis**. Point out the `ClarifyCard` pause and `thread_id`. Answer `"Software Engineering"` and `"Austin, TX"`, click **Submit Answers & Resume**.
- **Say:** *"'Engineer, Texas' is ambiguous, so `clarify_interrupt_node` calls `interrupt()`, freezing state in `MemorySaver`. Submitting answers calls `Command(resume=...)` on the exact same `thread_id`, resuming cleanly without restarting."*

### 6. Exports & Verification (2:30 – 2:50)
- **Show:** Click **Download JSON** and **Download Markdown**, then briefly show `pytest` passing in terminal.
- **Say:** *"Both JSON and deterministic Markdown exports match the validated `MarketBrief` schema, and the full `pytest` suite verifies routing, retries, batching, and edge cases. Thanks for watching!"*
