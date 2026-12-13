"""Pydantic schemas for hiring requests, clarity checks, and search planning."""

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


WorkMode = Literal["remote", "onsite", "hybrid", "any"]


class HiringRequest(BaseModel):
    """Structured hiring request submitted by a recruiter or CSM."""

    role: str = Field(..., min_length=2, description="Target job role or title")
    location: str = Field(..., min_length=2, description="Target city, state, country, or remote region")
    seniority: Optional[str] = Field(default=None, description="Optional seniority level (e.g., Junior, Mid, Senior)")
    work_mode: Optional[WorkMode] = Field(default=None, description="Optional work mode preference")
    currency: Optional[str] = Field(default=None, description="Preferred 3-letter ISO currency code (e.g., USD, INR)")
    enable_plan_approval: bool = Field(
        default=False,
        description="Optional second HITL pause allowing user to inspect/edit search plan before fetching",
    )
    user_id: str = Field(default="default", description="User identifier for cross-run preference store")

    @field_validator("role", "location")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class ClarityCheck(BaseModel):
    """Structured evaluation of whether a hiring request is specific enough to search."""

    is_clear: bool = Field(..., description="True if role and location are specific enough; False if ambiguous")
    reason: str = Field(..., description="Brief explanation of why the request is clear or ambiguous")
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 targeted clarifying questions if is_clear is False; empty if True",
    )


class SearchPlan(BaseModel):
    """Structured search plan drafted before calling the jobs API."""

    primary_role: str = Field(..., description="Canonical primary job title to search")
    title_variants: list[str] = Field(
        ..., min_length=1, max_length=5, description="Search title variations (2-4 recommended)"
    )
    location: str = Field(..., description="Normalized location string for Adzuna `where` parameter")
    country: str = Field(
        default="us",
        min_length=2,
        max_length=2,
        description="Two-letter Adzuna country code (e.g., us, in, gb, ca, au, de, sg)",
    )
    seniority: Optional[str] = Field(default=None, description="Resolved seniority if specified")
    work_mode: Optional[str] = Field(default=None, description="Resolved work mode if specified")
    max_days_old: int = Field(default=30, ge=1, le=180, description="Posting recency window in days")
    target_postings: int = Field(default=100, ge=10, le=300, description="Target number of postings to collect")
    strategy: str = Field(..., description="Short rationale for chosen queries and parameters")

    @field_validator("country")
    @classmethod
    def lowercase_country(cls, value: str) -> str:
        return value.strip().lower()
