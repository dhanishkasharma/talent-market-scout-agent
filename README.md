# Talent Market Scout Agent

A human-in-the-loop AI agent built with **LangGraph**, **LangChain**, **FastAPI**, and **React** that turns a hiring request (e.g., `"Data Analyst, Bangalore"` or `"Engineer, Texas"`) into an evidence-backed talent market brief containing demand volume, compensation bands, top requested skills, hiring outlook, and full audit notes.

- **Live Web App:** https://talent-market-scout-ui.onrender.com
- **Live Backend API & Swagger Docs:** https://talent-market-scout-agent-c1hj.onrender.com/docs *(Health: `/api/health`)*
- **Technical Write-Up:** [docs/writeup.md](docs/writeup.md)

> *Note: Hosted on Render's free tier — the first request after 15 minutes of inactivity may take ~30–50s to wake the backend.*

---

## Features
- **Explicit LangGraph `StateGraph`** with typed `ScoutState` (`TypedDict` + Pydantic models) and reducer-backed parallel aggregation.
- **Human-in-the-Loop (`interrupt()` + `Command(resume=...)`)**:
  - Evaluates whether a hiring request is clear or ambiguous.
  - Clear requests (e.g., `"Data Analyst, Bangalore"`) skip clarification automatically.
  - Ambiguous requests (e.g., `"Engineer, Texas"`) pause, ask 1–3 targeted questions, persist state in `MemorySaver`, and resume on the exact same `thread_id`.
  - Handles vague answers (`"any"`, `"not sure"`) without looping endlessly.
  - Optional second HITL pause allowing recruiters to review/edit the `SearchPlan` before querying Adzuna.
- **Model-Driven Tool Calling**: Exposes the Adzuna Jobs API as a LangChain `@tool` (`search_jobs_adzuna`) bound via `llm.bind_tools(...)` with a bounded tool-calling loop.
- **Resilient Search Broadening (Max 2 Retries)**:
  - Retry 1 relaxes seniority filters and widens recency window.
  - Retry 2 broadens geography (city → state/country).
  - Caps at 2 retries and documents sample limitations honestly.
- **Scale & Accuracy (>200 Postings + Deterministic Math)**:
  - Splits >200 postings into batches (default 40/batch) and processes them in parallel using LangGraph's `Send` API.
  - Uses deterministic Python for 3-tier deduplication, annual salary normalization, P25/median/P75 percentiles, and once-per-posting canonical skill counting.
- **Structured Output (JSON + Markdown)**: Produces validated `MarketBrief` Pydantic objects and renders deterministic Markdown.
- **Long-Term Preferences (`InMemoryStore`)**: Remembers preferred currency per `user_id` across separate runs.
- **Recruiter Web UI**: React + Vite + Tailwind + Recharts dashboard with interactive HITL pause cards, live stage tracker, charts, and JSON/Markdown downloads.

---

## Graph Workflow

```text
START -> intake_node -> validate_request_node
  ├─[clear]──────> plan_search_node
  └─[ambiguous]──> clarify_interrupt_node (interrupt) -> resolve_request_node -> plan_search_node
                         │
        ┌────────────────┴────────────────┐
        v [plan approval enabled]         v [direct]
  approve_plan_interrupt_node       fetch_postings_node <─────────┐
        └───────────────────────────────> │                       │
                                          v                       │
                              normalize_and_dedupe_node           │
                                          │                       │
                                          v                       │
                            evaluate_posting_count_node           │
                                  ├──[too few & retry < 2]──> broaden_search_node
                                  ├──[0 postings]───────────> merge_metrics_node
                                  └──[Send() batches]──> analyze_batch_node (parallel)
                                                                  │
                                                                  v
                                                        merge_metrics_node
                                                                  │
                                                                  v
                                                        generate_brief_node -> format_outputs_node -> END
```

---

## Technology Stack
- **Backend**: Python 3.12, FastAPI, Uvicorn, Pydantic v2, httpx
- **Agent**: LangGraph (`StateGraph`, `interrupt`, `Command`, `MemorySaver`, `InMemoryStore`, `Send`), LangChain (`@tool`, `bind_tools`, `with_structured_output`, `with_retry`, `with_fallbacks`)
- **LLM Providers**: Configurable via `.env` (`gemini`, `openai`, or `anthropic`)
- **Jobs API**: Official Adzuna Public Jobs API (`/v1/api/jobs/{country}/search/{page}`)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Recharts
- **Testing**: `pytest`, `pytest-mock`, `respx`, FastAPI `TestClient`

---

## Setup & Installation

### 1. Clone and configure environment
```powershell
git clone <your-public-repo-url>
cd talent-market-scout-agent
Copy-Item .env.example .env
```
Edit `.env` and add:
- Your LLM provider (`LLM_PROVIDER=gemini|openai|anthropic`) and matching API key (`GOOGLE_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`).
- Your free Adzuna developer credentials (`ADZUNA_APP_ID` and `ADZUNA_APP_KEY` from https://developer.adzuna.com/).

### 2. Backend setup (Windows PowerShell)
```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```
*(Or with `pip`: `python -m venv .venv; .venv\Scripts\pip.exe install -e ".[dev]"`)*

### 3. Frontend setup
```powershell
cd frontend
npm install
cd ..
```

---

## Running the Application

### Backend API
```powershell
.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload --port 8000
```
API docs available at `http://localhost:8000/docs`.

### Frontend UI
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173`.

### CLI Runner (no UI required)
```powershell
# Clear request
.venv\Scripts\python.exe backend\scripts\run_cli.py --role "Data Analyst" --location "Bangalore" --out-dir samples\clear_data_analyst_bangalore

# Ambiguous request (triggers interactive pause in terminal)
.venv\Scripts\python.exe backend\scripts\run_cli.py --role "Engineer" --location "Texas" --out-dir samples\ambiguous_engineer_texas
```

---

## Running Tests
All automated unit, graph integration, and FastAPI tests run offline with mocked HTTP (`respx`) and mocked LLMs:
```powershell
.venv\Scripts\python.exe -m pytest
```
Frontend TypeScript & Vite production build check:
```powershell
cd frontend
npm run build
```

---

## Sample Runs
See `samples/` for two live Adzuna + Gemini runs (each with `brief.json`, `brief.md`, and `run_meta.json`):
- `samples/clear_data_analyst_bangalore/` — Clear request (`"Data Analyst, Bangalore"`) skipping clarification (`50` unique/relevant postings).
- `samples/ambiguous_engineer_texas/` — Ambiguous request (`"Engineer, Texas"`) triggering Step 2 `interrupt()` with 3 clarifying questions and resuming on the same `thread_id` (`48` unique/relevant postings).

---

## Confidence Tag Thresholds
- **High**: ≥ 30 relevant postings (or ≥ 15 explicit pay disclosures for compensation insights).
- **Medium**: 10–29 relevant postings (or 5–14 pay disclosures), or broadened search.
- **Low**: < 10 relevant postings (or < 5 pay disclosures), or retries exhausted with sparse data.

---

## Known Limitations
1. **In-Memory Checkpointer**: `MemorySaver` and `InMemoryStore` keep state inside process memory; restarting the backend clears active thread history (for multi-worker production, swap in `PostgresSaver` / `SqliteSaver`).
2. **Salary Disclosure Bias**: Many employers omit pay or provide Adzuna predicted estimates; predicted estimates are excluded from primary medians so pay bands can have smaller sample sizes.
3. **Static FX Reference Table**: Cross-currency conversions use a static reference FX table rather than a live FX API, with source & date logged in `run_notes`.
4. **Adzuna Coverage**: Coverage varies by country and niche specialization; Adzuna free tier caps `results_per_page` at 50.

---

## Deployment
- **Live Frontend:** https://talent-market-scout-ui.onrender.com
- **Live Backend:** https://talent-market-scout-agent-c1hj.onrender.com
- Deployment manifests are provided under `deployment/`:
  - `deployment/render.yaml` for Render backend + static frontend deployment.
  - `deployment/Dockerfile` for containerized FastAPI deployment.
