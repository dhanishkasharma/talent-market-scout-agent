"""FastAPI integration tests covering runs, interrupt/resume, exports, health, and errors."""

from unittest.mock import patch

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.runner import reset_runner
from tests.test_graph_routing import FakeStructuredRunnable, FakeToolCallingLLM, _make_adzuna_payload


def test_health_endpoint():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "llm_provider" in body


def test_unknown_thread_returns_404():
    reset_runner()
    client = TestClient(app)
    resp = client.get("/api/runs/does-not-exist")
    assert resp.status_code == 404
    resp_resume = client.post("/api/runs/does-not-exist/resume", json={"resume_data": {}})
    assert resp_resume.status_code == 404


@respx.mock
def test_api_start_interrupt_resume_and_exports(monkeypatch):
    reset_runner()
    monkeypatch.setenv("ADZUNA_APP_ID", "test_id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test_key")
    monkeypatch.setenv("GOOGLE_API_KEY", "test_key")
    get_settings.cache_clear()

    respx.get("https://api.adzuna.com/v1/api/jobs/us/search/1").mock(
        return_value=httpx.Response(200, json=_make_adzuna_payload(18, prefix="api", salary=125000.0))
    )

    client = TestClient(app)
    with (
        patch("app.graph.nodes.get_structured_llm", side_effect=lambda s, **kw: FakeStructuredRunnable(s, clear_mode=False)),
        patch("app.graph.nodes.get_llm", side_effect=lambda **kw: FakeToolCallingLLM(country="us", where="Austin, TX", what="Software Engineer")),
    ):
        start_resp = client.post("/api/runs", json={"role": "Engineer", "location": "Texas"})
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        assert start_data["status"] == "interrupted"
        tid = start_data["thread_id"]

        # Check export blocked before completion
        pre_export = client.get(f"/api/runs/{tid}/export?format=json")
        assert pre_export.status_code == 409

        questions = start_data["interrupt_payload"]["questions"]
        resume_resp = client.post(
            f"/api/runs/{tid}/resume",
            json={"resume_data": {questions[0]: "Software", questions[1]: "Austin, TX"}},
        )
        assert resume_resp.status_code == 200
        resumed = resume_resp.json()
        assert resumed["status"] == "completed"
        assert resumed["market_brief"]["role_title"] == "Software Engineer"

        # Status endpoint
        get_resp = client.get(f"/api/runs/{tid}")
        assert get_resp.status_code == 200
        assert get_resp.json()["status"] == "completed"

        # Export JSON & Markdown
        json_exp = client.get(f"/api/runs/{tid}/export?format=json")
        assert json_exp.status_code == 200
        assert json_exp.json()["hiring_outlook"]["rating"] == "Competitive"

        md_exp = client.get(f"/api/runs/{tid}/export?format=markdown")
        assert md_exp.status_code == 200
        assert "# Talent Market Brief:" in md_exp.text
