"""FastAPI REST API exposing the Talent Market Scout LangGraph agent."""

import json
import logging
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas.request import HiringRequest
from app.services.runner import get_runner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="Talent Market Scout Agent API",
    version="0.1.0",
    description="Human-in-the-loop LangGraph backend turning hiring requests into evidence-backed market briefs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ResumeRunRequest(BaseModel):
    """Payload to resume a paused LangGraph execution."""

    resume_data: Any = Field(..., description="Clarification answers dict/string or search plan approval payload")


class RunResponse(BaseModel):
    """Standardized response returned for start, resume, and status endpoints."""

    thread_id: str
    status: Literal["interrupted", "completed"]
    execution_status: str
    interrupt_payload: Optional[dict[str, Any]] = None
    retry_count: int = 0
    postings_count: int = 0
    run_notes: list[str] = Field(default_factory=list)
    error_log: list[str] = Field(default_factory=list)
    metrics: Optional[dict[str, Any]] = None
    market_brief: Optional[dict[str, Any]] = None
    brief_markdown: Optional[str] = None


@app.get("/")
def root() -> dict[str, str]:
    """Root endpoint pointing callers to interactive API docs and health check."""
    return {
        "service": "Talent Market Scout Agent API",
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Return backend service health and non-sensitive configuration readiness."""
    cfg = get_settings()
    return {
        "status": "ok",
        "llm_provider": cfg.llm_provider,
        "llm_configured": cfg.has_llm_credentials(),
        "adzuna_configured": cfg.has_adzuna_credentials,
        "min_postings_threshold": cfg.min_postings_threshold,
        "batch_size": cfg.batch_size,
    }


@app.post("/api/runs", response_model=RunResponse)
def start_run(request: HiringRequest) -> RunResponse:
    """Start a new Talent Market Scout graph execution."""
    runner = get_runner()
    try:
        result = runner.start_run(request)
        return RunResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unhandled error starting run")
        raise HTTPException(status_code=500, detail=f"Failed to execute scout run: {exc}") from exc


@app.post("/api/runs/{thread_id}/resume", response_model=RunResponse)
def resume_run(thread_id: str, payload: ResumeRunRequest) -> RunResponse:
    """Resume a paused run on the exact same thread_id using Command(resume=...)."""
    runner = get_runner()
    try:
        result = runner.resume_run(thread_id=thread_id, resume_data=payload.resume_data)
        return RunResponse(**result)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unhandled error resuming thread %s", thread_id)
        raise HTTPException(status_code=500, detail=f"Failed to resume scout run: {exc}") from exc


@app.get("/api/runs/{thread_id}", response_model=RunResponse)
def get_run(thread_id: str) -> RunResponse:
    """Retrieve current checkpointed status and results for a run."""
    runner = get_runner()
    try:
        result = runner.get_run_state(thread_id=thread_id)
        return RunResponse(**result)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/runs/{thread_id}/export")
def export_run(
    thread_id: str,
    format: Literal["json", "markdown"] = Query(default="json", description="Export format: json or markdown"),
):
    """Export the validated MarketBrief as downloadable JSON or Markdown."""
    runner = get_runner()
    try:
        state = runner.get_run_state(thread_id=thread_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if state["status"] != "completed" or not state.get("market_brief"):
        raise HTTPException(status_code=409, detail="Run has not completed yet; brief is unavailable for export.")

    if format == "markdown":
        md = state.get("brief_markdown") or ""
        return PlainTextResponse(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="market_brief_{thread_id[:8]}.md"'},
        )

    return JSONResponse(
        content=json.loads(json.dumps(state["market_brief"])),
        headers={"Content-Disposition": f'attachment; filename="market_brief_{thread_id[:8]}.json"'},
    )
