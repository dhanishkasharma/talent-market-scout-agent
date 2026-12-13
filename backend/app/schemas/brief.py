"""Pydantic schemas for the final structured Market Brief output."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


ConfidenceLevel = Literal["High", "Medium", "Low"]
OutlookRating = Literal["Favourable", "Competitive", "Hard to fill"]


class MarketInsight(BaseModel):
    """Single evidence-backed finding with an explicit confidence tag and posting count."""

    category: Literal["Demand", "Compensation", "Skills", "Market Dynamics"]
    finding: str = Field(..., description="Specific, concrete insight grounded in metrics")
    confidence: ConfidenceLevel = Field(
        ..., description="High (>=30 postings / >=15 pay), Medium (10-29 / 5-14), or Low (<10 / <5)"
    )
    evidence_count: int = Field(..., ge=0, description="Exact number of real postings supporting this finding")
    justification: str = Field(..., description="Why this confidence tag was assigned")
    caveat: Optional[str] = Field(default=None, description="Explicit caveat when evidence is partial or mixed")


class MarketRecommendations(BaseModel):
    """Actionable hiring recommendations for the recruiter or client."""

    suggested_title: str = Field(..., description="Recommended job title for the campaign")
    recommended_salary_band: str = Field(..., description="Recommended salary range in target currency & period, or disclosure gap note")
    top_skills_to_lead_with: list[str] = Field(
        default_factory=list, description="Top skills to highlight at the top of the job description"
    )
    reasoning: str = Field(..., description="Evidence-backed rationale connecting recommendations to observed postings")


class HiringOutlook(BaseModel):
    """Single overall hiring difficulty assessment for the role and market."""

    rating: OutlookRating = Field(..., description="Exactly one of Favourable, Competitive, or Hard to fill")
    reason: str = Field(..., description="Concise one-line explanation grounded in observed demand and pay signals")


class RunNotes(BaseModel):
    """Execution audit trail for full transparency."""

    questions_asked: list[str] = Field(default_factory=list)
    answers_given: dict[str, str] = Field(default_factory=dict)
    search_queries_used: list[str] = Field(default_factory=list)
    postings_fetched: int = 0
    postings_analysed: int = 0
    retries_used: int = 0
    assumptions: list[str] = Field(default_factory=list)
    api_warnings: list[str] = Field(default_factory=list)
    salary_data_limitations: list[str] = Field(default_factory=list)
    other_notes: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    """Complete structured talent market brief produced via LLM structured output."""

    role_title: str
    location: str
    summary: str = Field(..., description="2-3 concise sentences summarizing the market for this role and location")
    insights: list[MarketInsight] = Field(..., min_length=1)
    recommendations: MarketRecommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
