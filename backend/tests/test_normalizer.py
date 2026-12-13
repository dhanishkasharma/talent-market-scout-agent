"""Unit tests for job normalization, deduplication, salary standardization, and percentile math."""

from datetime import datetime, timezone

from app.schemas.posting import BatchAnalysis, BatchPostingExtraction
from app.services.normalizer import (
    aggregate_market_metrics,
    compute_percentile,
    deduplicate_postings,
    normalize_raw_posting,
)


def test_deduplicate_three_tiers():
    raw = [
        {
            "id": "101",
            "title": "Data Analyst",
            "company": {"display_name": "Acme Corp"},
            "location": {"display_name": "Bangalore"},
            "redirect_url": "https://jobs.example.com/101?utm_source=adzuna",
            "salary_min": 1200000,
            "salary_max": 1600000,
            "_adzuna_country": "in",
        },
        # Duplicate by ID
        {
            "id": "101",
            "title": "Data Analyst",
            "company": {"display_name": "Acme Corp"},
            "location": {"display_name": "Bangalore"},
            "redirect_url": "https://jobs.example.com/other",
            "_adzuna_country": "in",
        },
        # Duplicate by canonicalized URL
        {
            "id": "102",
            "title": "Data Analyst II",
            "company": {"display_name": "Acme Corp"},
            "location": {"display_name": "Bangalore"},
            "redirect_url": "https://jobs.example.com/101?utm_campaign=xyz",
            "_adzuna_country": "in",
        },
        # Duplicate by title+company+location fingerprint
        {
            "id": "103",
            "title": "Data Analyst",
            "company": {"display_name": "Acme Corp"},
            "location": {"display_name": "Bangalore"},
            "redirect_url": "https://mirror.example.com/job-999",
            "_adzuna_country": "in",
        },
        # Distinct posting
        {
            "id": "104",
            "title": "Senior Data Analyst",
            "company": {"display_name": "Beta Analytics"},
            "location": {"display_name": "Bangalore"},
            "redirect_url": "https://jobs.example.com/104",
            "_adzuna_country": "in",
        },
    ]

    deduped, _ = deduplicate_postings([], raw, target_currency="INR")
    assert len(deduped) == 2
    assert [p.job_id for p in deduped] == ["101", "104"]


def test_salary_periods_missing_predicted_and_currency():
    ref = datetime(2026, 12, 10, tzinfo=timezone.utc)
    # 1. Explicit hourly rate
    p_hourly, _ = normalize_raw_posting(
        {
            "id": "h1",
            "title": "Data Engineer",
            "company": {"display_name": "Hourly Co"},
            "location": {"display_name": "Austin, TX"},
            "description": "Contract role paying $50 per hour W2.",
            "salary_min": 50,
            "salary_max": 60,
            "salary_is_predicted": "0",
            "_adzuna_country": "us",
        },
        target_currency="USD",
        reference_time=ref,
    )
    assert p_hourly.salary_period_raw == "hourly"
    assert p_hourly.salary_annual_target == 55.0 * 2080.0

    # 2. Predicted salary must be excluded from disclosed pay
    p_pred, _ = normalize_raw_posting(
        {
            "id": "p1",
            "title": "Data Engineer",
            "company": {"display_name": "Pred Co"},
            "location": {"display_name": "Austin, TX"},
            "description": "Full time annual role",
            "salary_min": 110000,
            "salary_max": 130000,
            "salary_is_predicted": "1",
            "_adzuna_country": "us",
        },
        target_currency="USD",
        reference_time=ref,
    )
    assert p_pred.salary_is_predicted is True
    assert p_pred.salary_annual_target is None
    assert p_pred.salary_excluded_reason == "predicted_only"

    # 3. Missing salary must NOT be treated as 0
    p_missing, _ = normalize_raw_posting(
        {
            "id": "m1",
            "title": "Data Engineer",
            "company": {"display_name": "NoPay Co"},
            "location": {"display_name": "Austin, TX"},
            "_adzuna_country": "us",
        },
        target_currency="USD",
        reference_time=ref,
    )
    assert p_missing.salary_annual_target is None
    assert p_missing.salary_excluded_reason == "missing"

    # 4. Small unlabelled salary without period cue is NOT guessed as annual
    p_ambig, _ = normalize_raw_posting(
        {
            "id": "a1",
            "title": "Data Engineer",
            "company": {"display_name": "Ambig Co"},
            "location": {"display_name": "Austin, TX"},
            "description": "Great benefits.",
            "salary_min": 45,
            "salary_max": 55,
            "_adzuna_country": "us",
        },
        target_currency="USD",
        reference_time=ref,
    )
    assert p_ambig.salary_period_raw == "unknown"
    assert p_ambig.salary_annual_target is None
    assert p_ambig.salary_excluded_reason == "unknown_period"


def test_percentile_and_aggregation_accuracy():
    vals = [60000.0, 80000.0, 100000.0, 120000.0, 140000.0]
    assert compute_percentile(vals, 50.0) == 100000.0
    assert compute_percentile(vals, 25.0) == 80000.0
    assert compute_percentile(vals, 75.0) == 120000.0
    assert compute_percentile([], 50.0) is None

    raw = [
        {
            "id": str(i),
            "title": "Data Analyst",
            "company": {"display_name": "Co A" if i < 3 else "Co B"},
            "location": {"display_name": "Austin, TX"},
            "description": f"Requisition #{i} for analytics team.",
            "created": "2026-12-09T10:00:00Z",
            "salary_min": sal,
            "salary_max": sal,
            "salary_is_predicted": "0",
            "_adzuna_country": "us",
        }
        for i, sal in enumerate([60000, 80000, 100000, 120000, None])
    ]
    postings, fx_notes = deduplicate_postings([], raw, target_currency="USD")
    analyses = [
        BatchAnalysis(
            batch_index=0,
            items=[
                BatchPostingExtraction(job_id="0", is_relevant=True, skills=["SQL", "Postgres"]),
                BatchPostingExtraction(job_id="1", is_relevant=True, skills=["PostgreSQL", "Python"]),
                BatchPostingExtraction(job_id="2", is_relevant=True, skills=["SQL", "Python", "Python"]),
                BatchPostingExtraction(job_id="3", is_relevant=True, skills=["Tableau"]),
                BatchPostingExtraction(job_id="4", is_relevant=False, skills=["Java"]),
            ],
        )
    ]

    metrics = aggregate_market_metrics(postings, analyses, target_currency="USD", fx_notes=fx_notes)
    assert metrics.total_fetched_unique == 5
    assert metrics.relevant_postings_count == 4  # job 4 excluded as irrelevant
    assert metrics.disclosed_salary_count == 4
    assert metrics.salary_disclosure_pct == 100.0
    assert metrics.median_salary == 90000.0
    assert metrics.p25_salary == 75000.0
    assert metrics.p75_salary == 105000.0
    skills_map = {s.skill: s.count for s in metrics.top_skills}
    assert skills_map["PostgreSQL"] == 2
    assert skills_map["SQL"] == 2
    assert skills_map["Python"] == 2  # counted once per posting for job 2
    assert "Java" not in skills_map
