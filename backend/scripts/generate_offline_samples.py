"""Generate offline sample runs using the real LangGraph StateGraph and synthetic Adzuna fixtures.

NOTE: These outputs are explicitly marked as offline synthetic demonstrations because
live LLM and Adzuna API keys are not configured in this environment.
Run `backend/scripts/run_cli.py` with live `.env` credentials to overwrite with live API results.
"""

import json
from pathlib import Path
import sys
from unittest.mock import patch

import httpx
import respx

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.schemas.request import HiringRequest
from app.services.runner import ScoutRunner
from tests.test_graph_routing import FakeStructuredRunnable, FakeToolCallingLLM


def _synthetic_bangalore_payload() -> dict:
    companies = ["Flipkart", "Swiggy", "Razorpay", "Infosys", "PhonePe", "Zomato"]
    salaries = [1100000, 1350000, 1500000, 1650000, 1850000, None]
    results = []
    for i in range(18):
        sal = salaries[i % len(salaries)]
        results.append(
            {
                "id": f"syn_blr_{i + 1}",
                "title": "Data Analyst" if i % 3 != 0 else "Senior Data Analyst",
                "company": {"display_name": companies[i % len(companies)]},
                "location": {"display_name": "Bangalore, Karnataka"},
                "created": "2026-12-09T10:00:00Z" if i < 12 else "2026-11-28T10:00:00Z",
                "redirect_url": f"https://example.invalid/jobs/blr/{i + 1}",
                "salary_min": sal,
                "salary_max": (sal + 300000) if sal else None,
                "salary_is_predicted": "0",
                "description": (
                    f"[SYNTHETIC OFFLINE FIXTURE #{i + 1}] Seeking Data Analyst proficient in "
                    "SQL, Postgres, Python, PowerBI, and Tableau."
                ),
            }
        )
    return {"count": 18, "results": results}


def _synthetic_texas_payload() -> dict:
    companies = ["Atlassian", "Oracle", "Indeed", "Dell Technologies", "Cloudflare"]
    salaries = [115000, 128000, 140000, 152000, None]
    results = []
    for i in range(18):
        sal = salaries[i % len(salaries)]
        results.append(
            {
                "id": f"syn_atx_{i + 1}",
                "title": "Software Engineer" if i % 2 == 0 else "Backend Software Engineer",
                "company": {"display_name": companies[i % len(companies)]},
                "location": {"display_name": "Austin, Texas"},
                "created": "2026-12-10T12:00:00Z",
                "redirect_url": f"https://example.invalid/jobs/atx/{i + 1}",
                "salary_min": sal,
                "salary_max": (sal + 20000) if sal else None,
                "salary_is_predicted": "0",
                "description": (
                    f"[SYNTHETIC OFFLINE FIXTURE #{i + 1}] Software Engineer building APIs with "
                    "Python, TypeScript, Postgres, Docker, and AWS."
                ),
            }
        )
    return {"count": 18, "results": results}


def _write_sample(folder: Path, request_obj: HiringRequest, res: dict, note: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    brief = res["market_brief"]
    brief["run_notes"]["other_notes"].append(note)

    from app.schemas.brief import MarketBrief
    from app.services.markdown_renderer import render_brief_markdown

    validated = MarketBrief(**brief)
    md = render_brief_markdown(validated)

    (folder / "brief.json").write_text(json.dumps(validated.model_dump(), indent=2), encoding="utf-8")
    (folder / "brief.md").write_text(md, encoding="utf-8")
    meta = {
        "mode": "offline_synthetic_demonstration",
        "disclaimer": note,
        "thread_id": res["thread_id"],
        "request": request_obj.model_dump(),
        "retry_count": res["retry_count"],
        "postings_count": res["postings_count"],
        "questions_asked": validated.run_notes.questions_asked,
        "answers_given": validated.run_notes.answers_given,
        "metrics": res["metrics"],
    }
    (folder / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main() -> None:
    import os

    os.environ["ADZUNA_APP_ID"] = "offline_demo"
    os.environ["ADZUNA_APP_KEY"] = "offline_demo"
    os.environ["GOOGLE_API_KEY"] = "offline_demo"
    get_settings.cache_clear()

    disclaimer = (
        "OFFLINE SYNTHETIC DEMONSTRATION: Generated using mocked Adzuna & LLM fixtures "
        "because live API credentials were not configured. Run run_cli.py with real .env keys for live data."
    )

    with respx.mock() as mock_http:
        mock_http.get("https://api.adzuna.com/v1/api/jobs/in/search/1").mock(
            return_value=httpx.Response(200, json=_synthetic_bangalore_payload())
        )
        mock_http.get("https://api.adzuna.com/v1/api/jobs/us/search/1").mock(
            return_value=httpx.Response(200, json=_synthetic_texas_payload())
        )

        # Sample 1: Clear request ("Data Analyst, Bangalore")
        req1 = HiringRequest(role="Data Analyst", location="Bangalore", currency="INR")
        with (
            patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
            patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="in", where="Bangalore", what="Data Analyst")),
        ):
            runner = ScoutRunner()
            res1 = runner.start_run(req1)
        _write_sample(ROOT_DIR / "samples" / "clear_data_analyst_bangalore", req1, res1, disclaimer)

        # Sample 2: Ambiguous request ("Engineer, Texas") -> interrupt -> resume
        req2 = HiringRequest(role="Engineer", location="Texas", currency="USD")
        with (
            patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=False)),
            patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="Austin, TX", what="Software Engineer")),
        ):
            runner2 = ScoutRunner()
            paused = runner2.start_run(req2)
            qs = paused["interrupt_payload"]["questions"]
            answers = {
                qs[0]: "Software Engineering (Backend / Full-Stack)",
                qs[1]: "Austin, TX metro area",
            }
            res2 = runner2.resume_run(paused["thread_id"], answers)
        _write_sample(ROOT_DIR / "samples" / "ambiguous_engineer_texas", req2, res2, disclaimer)

    print("Generated offline synthetic samples in samples/")


if __name__ == "__main__":
    main()
