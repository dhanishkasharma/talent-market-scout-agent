"""Unit tests for skill canonicalization, once-per-posting counting, and Markdown rendering."""

from app.schemas.brief import (
    HiringOutlook,
    MarketBrief,
    MarketInsight,
    MarketRecommendations,
    RunNotes,
)
from app.services.markdown_renderer import render_brief_markdown
from app.services.skills import canonicalize_skills, extract_skills_rule_based


def test_canonicalize_skills_merges_variants_and_dedupes():
    raw = ["Postgres", "postgresql", "JS", "JavaScript", "PowerBI", "k8s", "py", "Python"]
    canon = canonicalize_skills(raw)
    assert canon == ["PostgreSQL", "JavaScript", "Power BI", "Kubernetes", "Python"]


def test_rule_based_fallback_skill_extraction():
    text = "Looking for SQL, Postgres, MS Excel, and Power BI experience. Python is a plus."
    skills = extract_skills_rule_based(text)
    assert "PostgreSQL" in skills
    assert "SQL" in skills
    assert "Microsoft Excel" in skills
    assert "Power BI" in skills
    assert "Python" in skills


def test_markdown_renderer_includes_all_five_sections():
    brief = MarketBrief(
        role_title="Data Analyst",
        location="Bangalore",
        summary="Strong demand for Data Analysts in Bangalore across tech and consulting firms.",
        insights=[
            MarketInsight(
                category="Demand",
                finding="42 relevant postings found in the last 30 days.",
                confidence="High",
                evidence_count=42,
                justification="Over 30 unique relevant postings observed.",
            )
        ],
        recommendations=MarketRecommendations(
            suggested_title="Data Analyst",
            recommended_salary_band="INR 900,000 - 1,500,000 / year",
            top_skills_to_lead_with=["SQL", "Python", "Power BI"],
            reasoning="Top skills appeared in >60% of postings.",
        ),
        hiring_outlook=HiringOutlook(
            rating="Competitive",
            reason="Multiple employers competing for SQL + BI talent.",
        ),
        run_notes=RunNotes(
            questions_asked=[],
            answers_given={},
            search_queries_used=["what='Data Analyst' where='Bangalore' country=in page=1"],
            postings_fetched=45,
            postings_analysed=42,
            retries_used=0,
            assumptions=["Target currency defaulted to INR."],
        ),
    )

    md = render_brief_markdown(brief)
    assert "## 1. Summary" in md
    assert "## 2. Hiring Outlook" in md
    assert "**Competitive**" in md
    assert "## 3. Market Insights" in md
    assert "[High Confidence | 42 postings]" in md
    assert "## 4. Recommendations" in md
    assert "## 5. Run Notes" in md
