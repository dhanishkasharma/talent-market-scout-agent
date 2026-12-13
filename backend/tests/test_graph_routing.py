"""Comprehensive LangGraph integration tests covering all routing, HITL, retry, batching, and error paths."""

import json
from typing import Any
from unittest.mock import patch

import httpx
import respx
from langchain_core.messages import AIMessage

from app.config import get_settings
from app.schemas.brief import (
    HiringOutlook,
    MarketBrief,
    MarketInsight,
    MarketRecommendations,
    RunNotes,
)
from app.schemas.posting import BatchAnalysis, BatchPostingExtraction
from app.schemas.request import ClarityCheck, HiringRequest, SearchPlan
from app.services.runner import ScoutRunner


def _make_adzuna_payload(count: int, prefix: str = "job", salary: float | None = 110000.0) -> dict[str, Any]:
    results = []
    for i in range(count):
        results.append(
            {
                "id": f"{prefix}_{i}",
                "title": "Data Analyst" if i % 2 == 0 else "Senior Data Analyst",
                "company": {"display_name": f"Company {i % 5}"},
                "location": {"display_name": "Bangalore" if prefix == "blr" else "Austin, TX"},
                "created": "2026-12-10T10:00:00Z",
                "redirect_url": f"https://jobs.example.com/{prefix}/{i}",
                "salary_min": salary,
                "salary_max": (salary + 20000.0) if salary else None,
                "salary_is_predicted": "0",
                "description": f"Req {prefix}-{i}: Seeking strong SQL, Postgres, Python, and PowerBI skills.",
            }
        )
    return {"count": count, "results": results}


class FakeStructuredRunnable:
    """Deterministic fake structured LLM runnable matching schema types."""

    def __init__(self, schema: type[Any], clear_mode: bool = True, fail_once: bool = False):
        self.schema = schema
        self.clear_mode = clear_mode
        self.fail_once = fail_once
        self.calls = 0

    def invoke(self, messages: list[Any]) -> Any:
        self.calls += 1
        if self.fail_once and self.calls == 1:
            raise ValueError("Simulated malformed LLM JSON output")

        if self.schema is ClarityCheck:
            if self.clear_mode:
                return ClarityCheck(is_clear=True, reason="Role and city are specific.", questions=[])
            return ClarityCheck(
                is_clear=False,
                reason="Role 'Engineer' and state 'Texas' are too broad.",
                questions=[
                    "Which engineering discipline are you hiring for (e.g., Software, Civil, Mechanical)?",
                    "Are you targeting all of Texas or a specific metro like Austin or Dallas?",
                ],
            )

        if self.schema is HiringRequest:
            return HiringRequest(
                role="Software Engineer",
                location="Austin, TX",
                seniority="Mid",
                work_mode="hybrid",
                currency="USD",
            )

        if self.schema is SearchPlan:
            return SearchPlan(
                primary_role="Data Analyst" if self.clear_mode else "Software Engineer",
                title_variants=["Data Analyst", "Business Data Analyst"] if self.clear_mode else ["Software Engineer", "Backend Engineer"],
                location="Bangalore" if self.clear_mode else "Austin, TX",
                country="in" if self.clear_mode else "us",
                max_days_old=30,
                target_postings=100,
                strategy="Targeted primary role and variant query.",
            )

        if self.schema is BatchAnalysis:
            human_text = messages[-1].content
            payload_json = human_text.split("):\n", 1)[-1]
            items_in = json.loads(payload_json)
            from app.services.skills import extract_skills_rule_based

            return BatchAnalysis(
                batch_index=0,
                items=[
                    BatchPostingExtraction(
                        job_id=item["job_id"],
                        is_relevant=True,
                        relevance_reason="Matches target role",
                        skills=extract_skills_rule_based(item.get("description_excerpt", "")) or ["SQL", "Postgres", "Python", "PowerBI"],
                    )
                    for item in items_in
                ],
            )

        if self.schema is MarketBrief:
            human_text = messages[-1].content
            ctx = json.loads(human_text.split(":\n", 1)[-1])
            metrics = ctx["metrics"]
            cnt = metrics["relevant_postings_count"]
            conf = "High" if cnt >= 30 else ("Medium" if cnt >= 10 else "Low")
            ccy = metrics.get("target_currency", "USD")
            p25 = metrics.get("p25_salary")
            p75 = metrics.get("p75_salary")
            med = metrics.get("median_salary")
            sal_band = (
                f"{ccy} {p25:,.0f} - {p75:,.0f} / year (median {med:,.0f})"
                if p25 and p75 and med
                else "Insufficient disclosed salary data"
            )
            top_skills = [s["skill"] for s in metrics.get("top_skills", [])[:5]] or ["SQL", "PostgreSQL", "Python"]
            return MarketBrief(
                role_title=ctx["role_title"],
                location=ctx["location"],
                summary=f"Market analysis for {ctx['role_title']} in {ctx['location']} across {cnt} relevant postings.",
                insights=[
                    MarketInsight(
                        category="Demand",
                        finding=f"Observed {cnt} relevant postings.",
                        confidence=conf,
                        evidence_count=cnt,
                        justification=f"Grounded in {cnt} deduplicated postings.",
                    )
                ],
                recommendations=MarketRecommendations(
                    suggested_title=ctx["role_title"],
                    recommended_salary_band=sal_band,
                    top_skills_to_lead_with=top_skills,
                    reasoning="Top skills and pay band observed across postings.",
                ),
                hiring_outlook=HiringOutlook(
                    rating="Competitive",
                    reason="Steady employer demand across multiple firms.",
                ),
                run_notes=RunNotes(),
            )

        raise AssertionError(f"Unexpected schema {self.schema}")


class FakeToolCallingLLM:
    """Fake LLM that supports bind_tools() and emits real search_jobs_adzuna tool calls."""

    def __init__(self, country: str = "us", where: str = "Austin, TX", what: str = "Software Engineer", pages: int = 1):
        self.country = country
        self.where = where
        self.what = what
        self.pages = pages
        self.turn = 0

    def bind_tools(self, tools: list[Any]) -> "FakeToolCallingLLM":
        return self

    def invoke(self, messages: list[Any]) -> AIMessage:
        self.turn += 1
        if self.turn == 1:
            tool_calls = [
                {
                    "name": "search_jobs_adzuna",
                    "args": {
                        "what": self.what,
                        "where": self.where,
                        "country": self.country,
                        "page": p,
                        "results_per_page": 50,
                        "max_days_old": 30,
                    },
                    "id": f"tc_{self.turn}_{p}",
                }
                for p in range(1, self.pages + 1)
            ]
            return AIMessage(content="", tool_calls=tool_calls)
        return AIMessage(content="Finished gathering postings.")


def _configure_env(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test_app_id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test_app_key")
    monkeypatch.setenv("GOOGLE_API_KEY", "test_google_key")
    get_settings.cache_clear()


@respx.mock
def test_clear_request_skips_clarification(monkeypatch):
    _configure_env(monkeypatch)
    respx.get("https://api.adzuna.com/v1/api/jobs/in/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(20, prefix="blr", salary=1400000.0))
    )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="in", where="Bangalore", what="Data Analyst")),
    ):
        runner = ScoutRunner()
        res = runner.start_run(HiringRequest(role="Data Analyst", location="Bangalore"))

    assert res["status"] == "completed"
    assert res["retry_count"] == 0
    assert res["metrics"]["relevant_postings_count"] == 20
    assert res["market_brief"]["run_notes"]["questions_asked"] == []
    assert "## 1. Summary" in res["brief_markdown"]


@respx.mock
def test_ambiguous_request_pauses_and_resumes_same_thread(monkeypatch):
    _configure_env(monkeypatch)
    respx.get("https://api.adzuna.com/v1/api/jobs/us/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(18, prefix="atx", salary=120000.0))
    )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=False)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="Austin, TX", what="Software Engineer")),
    ):
        runner = ScoutRunner()
        paused = runner.start_run(HiringRequest(role="Engineer", location="Texas"))
        assert paused["status"] == "interrupted"
        assert paused["interrupt_payload"]["type"] == "clarification"
        questions = paused["interrupt_payload"]["questions"]
        assert 1 <= len(questions) <= 3

        tid = paused["thread_id"]
        resumed = runner.resume_run(
            tid,
            {
                questions[0]: "Software Engineering",
                questions[1]: "Austin, TX",
            },
        )

    assert resumed["thread_id"] == tid
    assert resumed["status"] == "completed"
    assert resumed["market_brief"]["role_title"] == "Software Engineer"
    assert resumed["market_brief"]["run_notes"]["questions_asked"] == questions
    assert resumed["market_brief"]["run_notes"]["answers_given"][questions[0]] == "Software Engineering"


@respx.mock
def test_vague_clarification_answers_do_not_loop(monkeypatch):
    _configure_env(monkeypatch)
    respx.get("https://api.adzuna.com/v1/api/jobs/us/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(16, prefix="tx", salary=115000.0))
    )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=False)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="Texas", what="Software Engineer")),
    ):
        runner = ScoutRunner()
        paused = runner.start_run(HiringRequest(role="Engineer", location="Texas"))
        questions = paused["interrupt_payload"]["questions"]
        resumed = runner.resume_run(paused["thread_id"], {q: "not sure" for q in questions})

    assert resumed["status"] == "completed"
    assert any("vague clarification answer" in n.lower() for n in resumed["market_brief"]["run_notes"]["assumptions"])


@respx.mock
def test_max_two_retries_and_zero_postings_graceful(monkeypatch):
    _configure_env(monkeypatch)
    # Every search returns 0 postings -> should retry at most 2 times and finish cleanly with Low confidence
    respx.get(url__regex=r"https://api\.adzuna\.com/v1/api/jobs/.*/search/.*").mock(
        return_value=httpx.Response(200, json={"count": 0, "results": []})
    )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="in", where="SmallTown", what="Niche Role")),
    ):
        runner = ScoutRunner()
        res = runner.start_run(HiringRequest(role="Quantum Basket Weaver", location="SmallTown"))

    assert res["status"] == "completed"
    assert res["retry_count"] == 2
    assert res["metrics"]["relevant_postings_count"] == 0
    assert res["market_brief"]["insights"][0]["confidence"] == "Low"


@respx.mock
def test_over_200_postings_batch_send_parallel_merge(monkeypatch):
    _configure_env(monkeypatch)
    # 5 pages * 50 postings = 250 unique postings (>200!) -> 7 batches of <=40
    for page in range(1, 6):
        respx.get(f"https://api.adzuna.com/v1/api/jobs/us/search/{page}").mock(
            return_value=httpx.Response(200, json=_make_adzuna_payload(50, prefix=f"p{page}", salary=130000.0))
        )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="New York", what="Data Analyst", pages=5)),
    ):
        runner = ScoutRunner()
        res = runner.start_run(HiringRequest(role="Data Analyst", location="New York"))

    assert res["status"] == "completed"
    assert res["metrics"]["total_fetched_unique"] == 250
    assert res["metrics"]["relevant_postings_count"] == 250
    skills_map = {s["skill"]: s["count"] for s in res["metrics"]["top_skills"]}
    assert skills_map["PostgreSQL"] == 250  # Postgres canonicalized and merged across all 7 batches


@respx.mock
def test_optional_plan_approval_pause_and_api_429_recovery(monkeypatch):
    _configure_env(monkeypatch)
    # First HTTP call returns 429 rate limit, second succeeds via retry backoff
    route = respx.get("https://api.adzuna.com/v1/api/jobs/in/search/1")
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "0.1"}),
        httpx.Response(200, json=_make_adzuna_payload(18, prefix="blr2", salary=1500000.0)),
    ]

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="in", where="Bangalore", what="Data Analyst")),
    ):
        runner = ScoutRunner()
        paused = runner.start_run(
            HiringRequest(role="Data Analyst", location="Bangalore", enable_plan_approval=True)
        )
        assert paused["status"] == "interrupted"
        assert paused["interrupt_payload"]["type"] == "plan_approval"

        resumed = runner.resume_run(
            paused["thread_id"],
            {"approved": True, "search_plan": {"title_variants": ["Data Analyst", "BI Analyst"]}},
        )

    assert resumed["status"] == "completed"
    assert resumed["metrics"]["relevant_postings_count"] == 18


@respx.mock
def test_long_term_store_remembers_currency_across_threads(monkeypatch):
    _configure_env(monkeypatch)
    respx.get("https://api.adzuna.com/v1/api/jobs/us/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(16, prefix="ny", salary=120000.0))
    )

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=True)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="New York", what="Data Analyst")),
    ):
        runner = ScoutRunner()
        run1 = runner.start_run(HiringRequest(role="Data Analyst", location="New York", currency="EUR", user_id="csm_alice"))
        assert run1["metrics"]["target_currency"] == "EUR"

        # Second run with no currency specified on a different thread_id should load EUR from Store
        run2 = runner.start_run(HiringRequest(role="Data Analyst", location="New York", user_id="csm_alice"))
        assert run2["thread_id"] != run1["thread_id"]
        assert run2["metrics"]["target_currency"] == "EUR"
        assert any("preference store" in note.lower() for note in run2["run_notes"])


@respx.mock
def test_malformed_llm_batch_falls_back_gracefully(monkeypatch):
    _configure_env(monkeypatch)
    respx.get("https://api.adzuna.com/v1/api/jobs/in/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(16, prefix="fb", salary=1350000.0))
    )

    def _failing_batch_factory(schema, **kw):
        if schema is BatchAnalysis:
            class _AlwaysFail:
                def invoke(self, _):
                    raise ValueError("Malformed JSON from LLM")
            return _AlwaysFail()
        return FakeStructuredRunnable(schema, clear_mode=True)

    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=_failing_batch_factory),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="in", where="Bangalore", what="Data Analyst")),
    ):
        runner = ScoutRunner()
        res = runner.start_run(HiringRequest(role="Data Analyst", location="Bangalore"))

    assert res["status"] == "completed"
    assert res["metrics"]["relevant_postings_count"] == 16
    assert any("deterministic skill extractor" in w.lower() for w in res["error_log"])
    skills_map = {s["skill"]: s["count"] for s in res["metrics"]["top_skills"]}
    assert skills_map["PostgreSQL"] == 16

