"""Job posting normalization, deduplication, salary standardization, and deterministic analytics."""

from collections import Counter
from datetime import datetime, timezone
import math
import re
from typing import Any, Optional
from urllib.parse import urlparse, urlunparse

from app.schemas.posting import (
    BatchAnalysis,
    EmployerCount,
    JobPosting,
    MarketMetrics,
    RecencyBucket,
    SalaryPeriod,
    SkillCount,
)
from app.services.skills import canonicalize_skills

# Country code -> native currency reported by Adzuna
COUNTRY_DEFAULT_CURRENCY: dict[str, str] = {
    "us": "USD",
    "in": "INR",
    "gb": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "es": "EUR",
    "it": "EUR",
    "at": "EUR",
    "be": "EUR",
    "sg": "SGD",
    "nz": "NZD",
    "ch": "CHF",
    "za": "ZAR",
    "br": "BRL",
    "mx": "MXN",
    "pl": "PLN",
}

# Reference static FX rates to USD (explicitly logged with source & date whenever applied)
FX_SOURCE_LABEL = "Static reference FX table (2026-12-01)"
FX_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "INR": 0.0118,
    "GBP": 1.27,
    "EUR": 1.06,
    "CAD": 0.72,
    "AUD": 0.65,
    "SGD": 0.74,
    "CHF": 1.13,
    "NZD": 0.59,
    "ZAR": 0.055,
    "BRL": 0.17,
    "MXN": 0.05,
    "PLN": 0.25,
}

# Conservative annualization multipliers when period is explicitly detected
PERIOD_MULTIPLIERS: dict[str, float] = {
    "hourly": 2080.0,   # 40 hrs/wk * 52 wks
    "daily": 260.0,     # 5 days/wk * 52 wks
    "weekly": 52.0,
    "monthly": 12.0,
    "annual": 1.0,
}

# Minimum plausible annual threshold by currency to avoid misclassifying unlabelled hourly/monthly numbers
MIN_PLAUSIBLE_ANNUAL: dict[str, float] = {
    "USD": 15000.0,
    "GBP": 12000.0,
    "EUR": 12000.0,
    "CAD": 18000.0,
    "AUD": 20000.0,
    "SGD": 18000.0,
    "INR": 120000.0,
}


def _clean_alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def canonicalize_url(raw_url: str) -> str:
    """Strip tracking query parameters and fragments from a job URL."""
    if not raw_url:
        return ""
    try:
        parsed = urlparse(raw_url.strip())
        clean_path = parsed.path.rstrip("/") or "/"
        return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), clean_path, "", "", ""))
    except Exception:
        return raw_url.strip().lower()


def classify_recency(created_at: Optional[str], reference_time: Optional[datetime] = None) -> RecencyBucket:
    """Bucket a posting timestamp into 0-7d, 8-14d, 15-30d, 31d+, or unknown."""
    if not created_at:
        return "unknown"
    try:
        iso_str = created_at.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = reference_time or datetime.now(timezone.utc)
        delta_days = max(0, (now - dt).days)
        if delta_days <= 7:
            return "0_7d"
        if delta_days <= 14:
            return "8_14d"
        if delta_days <= 30:
            return "15_30d"
        return "31d_plus"
    except Exception:
        return "unknown"


def detect_salary_period(
    raw_min: Optional[float],
    raw_max: Optional[float],
    currency: str,
    description: str,
    contract_time: str = "",
) -> SalaryPeriod:
    """Detect salary period conservatively without blind guessing."""
    text = f"{description or ''} {contract_time or ''}".lower()

    if re.search(r"\b(per\s*hour|hourly|/hr|/hour|an\s*hour)\b", text):
        return "hourly"
    if re.search(r"\b(per\s*day|daily|/day|a\s*day)\b", text):
        return "daily"
    if re.search(r"\b(per\s*week|weekly|/wk|/week|a\s*week)\b", text):
        return "weekly"
    if re.search(r"\b(per\s*month|monthly|/mo|/month|a\s*month)\b", text):
        return "monthly"
    if re.search(r"\b(per\s*annum|annual|annually|p\.a\.|/yr|/year|a\s*year|yearly)\b", text):
        return "annual"

    # Adzuna API generally standardizes `salary_min`/`salary_max` to annual figures,
    # except when hourly/day rates slip through as small numbers. We only treat
    # unlabelled values as annual when they clear a conservative annual floor.
    sample_val = raw_min if raw_min is not None else raw_max
    if sample_val is None or sample_val <= 0:
        return "unknown"

    floor = MIN_PLAUSIBLE_ANNUAL.get(currency, 10000.0)
    if sample_val >= floor:
        return "annual"
    return "unknown"


def convert_currency(amount: float, from_currency: str, to_currency: str) -> tuple[Optional[float], Optional[str]]:
    """Convert amount between supported currencies using the reference FX table."""
    src = (from_currency or "").upper()
    dst = (to_currency or "").upper()
    if src == dst:
        return round(amount, 2), None
    if src not in FX_TO_USD or dst not in FX_TO_USD:
        return None, f"Unsupported FX pair {src}->{dst}"
    usd_amount = amount * FX_TO_USD[src]
    converted = usd_amount / FX_TO_USD[dst]
    note = f"Converted {src} -> {dst} using {FX_SOURCE_LABEL}"
    return round(converted, 2), note


def normalize_raw_posting(
    raw: dict[str, Any],
    target_currency: str = "USD",
    reference_time: Optional[datetime] = None,
) -> tuple[JobPosting, Optional[str]]:
    """Convert a raw Adzuna JSON dict into a normalized JobPosting."""
    job_id = str(raw.get("id") or "").strip()
    title = str(raw.get("title") or "Untitled Role").strip()

    company_obj = raw.get("company")
    if isinstance(company_obj, dict):
        company = str(company_obj.get("display_name") or "Unknown Employer").strip()
    else:
        company = str(company_obj or "Unknown Employer").strip()

    location_obj = raw.get("location")
    if isinstance(location_obj, dict):
        location = str(location_obj.get("display_name") or "Unknown Location").strip()
    else:
        location = str(location_obj or "Unknown Location").strip()

    raw_url = str(raw.get("redirect_url") or raw.get("url") or "").strip()
    canon_url = canonicalize_url(raw_url)
    description = str(raw.get("description") or "").strip()
    created_at = raw.get("created")
    recency = classify_recency(str(created_at) if created_at else None, reference_time=reference_time)

    # Fallback deterministic ID if source omitted id
    if not job_id:
        job_id = f"fp::{_clean_alnum(title)}::{_clean_alnum(company)}::{_clean_alnum(location)}"

    country = str(raw.get("_adzuna_country") or "us").lower()
    raw_currency = str(raw.get("salary_currency") or COUNTRY_DEFAULT_CURRENCY.get(country, "USD")).upper()

    def _to_float(val: Any) -> Optional[float]:
        if val is None or val == "":
            return None
        try:
            num = float(val)
            return num if num > 0 else None
        except (TypeError, ValueError):
            return None

    sal_min = _to_float(raw.get("salary_min"))
    sal_max = _to_float(raw.get("salary_max"))
    is_predicted = str(raw.get("salary_is_predicted", "0")).strip().lower() in {"1", "true", "yes"}

    period: SalaryPeriod = "unknown"
    annual_target: Optional[float] = None
    excluded_reason: Optional[str] = None
    fx_note: Optional[str] = None

    if sal_min is None and sal_max is None:
        excluded_reason = "missing"
    else:
        contract_time = str(raw.get("contract_time") or "")
        period = detect_salary_period(sal_min, sal_max, raw_currency, description, contract_time)
        if is_predicted:
            excluded_reason = "predicted_only"
        elif period == "unknown":
            excluded_reason = "unknown_period"
        else:
            vals = [v for v in (sal_min, sal_max) if v is not None]
            midpoint_raw = sum(vals) / len(vals)
            annual_native = midpoint_raw * PERIOD_MULTIPLIERS[period]
            converted, fx_note = convert_currency(annual_native, raw_currency, target_currency)
            if converted is None:
                excluded_reason = "unsupported_currency"
            else:
                annual_target = converted

    # Keep only audit-relevant original fields
    audit_source = {
        "id": raw.get("id"),
        "title": raw.get("title"),
        "company": raw.get("company"),
        "location": raw.get("location"),
        "created": raw.get("created"),
        "redirect_url": raw.get("redirect_url"),
        "salary_min": raw.get("salary_min"),
        "salary_max": raw.get("salary_max"),
        "salary_is_predicted": raw.get("salary_is_predicted"),
        "contract_time": raw.get("contract_time"),
        "_adzuna_country": country,
        "_query_what": raw.get("_query_what"),
        "_query_where": raw.get("_query_where"),
    }

    posting = JobPosting(
        job_id=job_id,
        canonical_url=canon_url,
        raw_url=raw_url,
        title=title,
        normalized_title=_clean_alnum(title),
        company=company,
        normalized_company=_clean_alnum(company),
        location=location,
        normalized_location=_clean_alnum(location),
        description=description,
        created_at=str(created_at) if created_at else None,
        recency_bucket=recency,
        salary_min_raw=sal_min,
        salary_max_raw=sal_max,
        salary_currency_raw=raw_currency if (sal_min or sal_max) else None,
        salary_period_raw=period,
        salary_is_predicted=is_predicted,
        salary_annual_target=annual_target,
        salary_target_currency=target_currency.upper() if annual_target is not None else None,
        salary_excluded_reason=excluded_reason,
        raw_source=audit_source,
    )
    return posting, fx_note


def deduplicate_postings(
    existing: list[JobPosting],
    incoming_raw: list[dict[str, Any]],
    target_currency: str = "USD",
    reference_time: Optional[datetime] = None,
) -> tuple[list[JobPosting], list[str]]:
    """Normalize incoming raw postings and deduplicate across 3 tiers:
    1. Adzuna job_id
    2. Canonicalized URL
    3. Fingerprint (normalized_title, normalized_company, normalized_location)
    """
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_fps: set[tuple[str, str, str, str]] = set()
    deduped: list[JobPosting] = []
    fx_notes: set[str] = set()

    def _register(post: JobPosting) -> None:
        desc_sig = _clean_alnum(post.description)[:120]
        fp = (post.normalized_title, post.normalized_company, post.normalized_location, desc_sig)
        if post.job_id in seen_ids:
            return
        if post.canonical_url and post.canonical_url in seen_urls:
            return
        if fp in seen_fps and fp[:3] != ("", "", ""):
            return
        seen_ids.add(post.job_id)
        if post.canonical_url:
            seen_urls.add(post.canonical_url)
        seen_fps.add(fp)
        deduped.append(post)

    for post in existing:
        _register(post)

    for raw in incoming_raw:
        if not isinstance(raw, dict):
            continue
        post, fx_note = normalize_raw_posting(raw, target_currency=target_currency, reference_time=reference_time)
        if fx_note:
            fx_notes.add(fx_note)
        _register(post)

    return deduped, sorted(fx_notes)


def compute_percentile(sorted_values: list[float], percentile: float) -> Optional[float]:
    """Compute exact linearly interpolated percentile (0..100) on sorted values."""
    if not sorted_values:
        return None
    n = len(sorted_values)
    if n == 1:
        return round(sorted_values[0], 2)
    rank = (percentile / 100.0) * (n - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(sorted_values[low], 2)
    fraction = rank - low
    interpolated = sorted_values[low] + fraction * (sorted_values[high] - sorted_values[low])
    return round(interpolated, 2)


def aggregate_market_metrics(
    postings: list[JobPosting],
    batch_analyses: list[BatchAnalysis],
    target_currency: str = "USD",
    fx_notes: Optional[list[str]] = None,
) -> MarketMetrics:
    """Compute all Demand, Compensation, and Skills statistics deterministically in Python."""
    total_unique = len(postings)
    if total_unique == 0:
        return MarketMetrics(
            total_fetched_unique=0,
            relevant_postings_count=0,
            target_currency=target_currency.upper(),
            fx_rate_notes=fx_notes or [],
        )

    # Map batch extraction results by job_id (deduped across batches)
    extraction_by_id: dict[str, tuple[bool, list[str]]] = {}
    for batch in batch_analyses:
        for item in batch.items:
            if item.job_id not in extraction_by_id:
                extraction_by_id[item.job_id] = (item.is_relevant, canonicalize_skills(item.skills))

    relevant_postings: list[JobPosting] = []
    skill_posting_counts: Counter[str] = Counter()

    for post in postings:
        if post.job_id in extraction_by_id:
            is_rel, skills = extraction_by_id[post.job_id]
        else:
            # If no batch entry exists (e.g. partial batch failure), keep posting as relevant with no skills
            is_rel, skills = True, []

        if not is_rel:
            continue

        relevant_postings.append(post)
        # Count each canonical skill strictly once per posting
        for skill in set(skills):
            skill_posting_counts[skill] += 1

    relevant_count = len(relevant_postings)

    # Recency counts
    recency_counts: dict[str, int] = {"0_7d": 0, "8_14d": 0, "15_30d": 0, "31d_plus": 0, "unknown": 0}
    employer_counter: Counter[str] = Counter()
    disclosed_salaries: list[float] = []
    predicted_count = 0
    excluded_reasons: Counter[str] = Counter()

    for post in relevant_postings:
        recency_counts[post.recency_bucket] = recency_counts.get(post.recency_bucket, 0) + 1
        if post.company and post.company.lower() != "unknown employer":
            employer_counter[post.company] += 1

        if post.salary_is_predicted:
            predicted_count += 1

        if post.salary_annual_target is not None:
            disclosed_salaries.append(post.salary_annual_target)
        elif post.salary_excluded_reason:
            excluded_reasons[post.salary_excluded_reason] += 1

    disclosed_salaries.sort()
    disclosed_count = len(disclosed_salaries)
    disclosure_pct = round((disclosed_count / relevant_count) * 100.0, 1) if relevant_count else 0.0

    top_employers = [
        EmployerCount(
            company=comp,
            count=cnt,
            share_pct=round((cnt / relevant_count) * 100.0, 1) if relevant_count else 0.0,
        )
        for comp, cnt in employer_counter.most_common(8)
    ]

    top_skills = [
        SkillCount(
            skill=skill,
            count=cnt,
            share_pct=round((cnt / relevant_count) * 100.0, 1) if relevant_count else 0.0,
        )
        for skill, cnt in skill_posting_counts.most_common(15)
    ]

    return MarketMetrics(
        total_fetched_unique=total_unique,
        relevant_postings_count=relevant_count,
        recency_counts=recency_counts,
        top_employers=top_employers,
        target_currency=target_currency.upper(),
        salary_period="annual",
        disclosed_salary_count=disclosed_count,
        predicted_salary_count=predicted_count,
        salary_disclosure_pct=disclosure_pct,
        min_salary=round(disclosed_salaries[0], 2) if disclosed_salaries else None,
        max_salary=round(disclosed_salaries[-1], 2) if disclosed_salaries else None,
        p25_salary=compute_percentile(disclosed_salaries, 25.0),
        median_salary=compute_percentile(disclosed_salaries, 50.0),
        p75_salary=compute_percentile(disclosed_salaries, 75.0),
        excluded_salary_reasons=dict(excluded_reasons),
        fx_rate_notes=fx_notes or [],
        top_skills=top_skills,
    )
