"""Pydantic schemas for normalized job postings, batch analysis, and aggregated metrics."""

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


RecencyBucket = Literal["0_7d", "8_14d", "15_30d", "31d_plus", "unknown"]
SalaryPeriod = Literal["hourly", "daily", "weekly", "monthly", "annual", "unknown"]


class JobPosting(BaseModel):
    """Normalized job posting preserving original API payload fields for auditability."""

    job_id: str
    canonical_url: str
    raw_url: str = ""
    title: str
    normalized_title: str
    company: str
    normalized_company: str
    location: str
    normalized_location: str
    description: str = ""
    created_at: Optional[str] = None
    recency_bucket: RecencyBucket = "unknown"
    salary_min_raw: Optional[float] = None
    salary_max_raw: Optional[float] = None
    salary_currency_raw: Optional[str] = None
    salary_period_raw: SalaryPeriod = "unknown"
    salary_is_predicted: bool = False
    salary_annual_target: Optional[float] = None
    salary_target_currency: Optional[str] = None
    salary_excluded_reason: Optional[str] = None
    raw_source: dict[str, Any] = Field(default_factory=dict)


class BatchPostingExtraction(BaseModel):
    """LLM extraction result for a single posting inside a batch."""

    job_id: str = Field(..., description="Exact job_id of the posting")
    is_relevant: bool = Field(..., description="Whether this posting truly matches the target role")
    relevance_reason: str = Field(default="", description="Brief justification if excluded or notable")
    skills: list[str] = Field(
        default_factory=list,
        description="Distinct canonical skills requested in this posting (counted once per posting)",
    )


class BatchAnalysis(BaseModel):
    """Structured output returned by analyzing one batch of postings."""

    batch_index: int = 0
    items: list[BatchPostingExtraction] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EmployerCount(BaseModel):
    """Top hiring employer count."""

    company: str
    count: int
    share_pct: float


class SkillCount(BaseModel):
    """Skill demand count across unique relevant postings."""

    skill: str
    count: int
    share_pct: float


class MarketMetrics(BaseModel):
    """Deterministic statistics computed across the unique relevant posting population."""

    total_fetched_unique: int = 0
    relevant_postings_count: int = 0
    recency_counts: dict[str, int] = Field(
        default_factory=lambda: {"0_7d": 0, "8_14d": 0, "15_30d": 0, "31d_plus": 0, "unknown": 0}
    )
    top_employers: list[EmployerCount] = Field(default_factory=list)
    target_currency: str = "USD"
    salary_period: str = "annual"
    disclosed_salary_count: int = 0
    predicted_salary_count: int = 0
    salary_disclosure_pct: float = 0.0
    min_salary: Optional[float] = None
    max_salary: Optional[float] = None
    p25_salary: Optional[float] = None
    median_salary: Optional[float] = None
    p75_salary: Optional[float] = None
    excluded_salary_reasons: dict[str, int] = Field(default_factory=dict)
    fx_rate_notes: list[str] = Field(default_factory=list)
    top_skills: list[SkillCount] = Field(default_factory=list)
