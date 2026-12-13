"""LangChain @tool wrapper for the official Adzuna Jobs API."""

import json
import logging
import time
from typing import Any, Literal

import httpx
from langchain_core.tools import tool

from app.config import get_settings

logger = logging.getLogger(__name__)

SUPPORTED_ADZUNA_COUNTRIES = {
    "au", "at", "be", "br", "ca", "ch", "de", "es", "fr", "gb",
    "in", "it", "mx", "nl", "nz", "pl", "ru", "sg", "us", "za",
}


def execute_adzuna_search(
    what: str,
    where: str = "",
    country: str = "us",
    page: int = 1,
    results_per_page: int = 50,
    max_days_old: int = 30,
    sort_by: Literal["relevance", "date", "salary"] = "relevance",
) -> dict[str, Any]:
    """Execute a resilient HTTP GET against Adzuna's search endpoint.

    Uses bounded exponential backoff on HTTP 429/5xx and network timeouts.
    Returns a structured dictionary with either postings or an explicit error.
    """
    settings = get_settings()
    if not settings.has_adzuna_credentials:
        return {
            "ok": False,
            "error": "missing_credentials",
            "message": "ADZUNA_APP_ID and ADZUNA_APP_KEY are not configured in environment.",
            "postings": [],
        }

    normalized_country = (country or "us").strip().lower()
    if normalized_country not in SUPPORTED_ADZUNA_COUNTRIES:
        normalized_country = "us"

    safe_page = max(1, min(int(page), 10))
    safe_rpp = max(1, min(int(results_per_page), 50))
    safe_days = max(1, min(int(max_days_old), 180))

    url = f"{settings.adzuna_base_url.rstrip('/')}/{normalized_country}/search/{safe_page}"
    params: dict[str, Any] = {
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key,
        "results_per_page": safe_rpp,
        "what": what.strip(),
        "max_days_old": safe_days,
        "sort_by": sort_by,
        "content-type": "application/json",
    }
    if where and where.strip():
        params["where"] = where.strip()

    max_attempts = 3
    last_error = "unknown_error"

    for attempt in range(1, max_attempts + 1):
        try:
            with httpx.Client(timeout=settings.adzuna_timeout_seconds) as client:
                response = client.get(url, params=params)

            if response.status_code == 429:
                retry_after = float(response.headers.get("Retry-After", attempt * 1.5))
                last_error = f"HTTP 429 rate limit on attempt {attempt}"
                logger.warning("Adzuna rate limited (429). Sleeping %.1fs", min(retry_after, 5.0))
                if attempt < max_attempts:
                    time.sleep(min(retry_after, 5.0))
                    continue
                return {
                    "ok": False,
                    "error": "rate_limited",
                    "message": last_error,
                    "postings": [],
                }

            if response.status_code >= 500:
                last_error = f"Adzuna server error HTTP {response.status_code}"
                logger.warning("%s on attempt %d", last_error, attempt)
                if attempt < max_attempts:
                    time.sleep(0.5 * (2 ** (attempt - 1)))
                    continue
                return {
                    "ok": False,
                    "error": "server_error",
                    "message": last_error,
                    "postings": [],
                }

            if response.status_code != 200:
                return {
                    "ok": False,
                    "error": f"http_{response.status_code}",
                    "message": f"Adzuna API returned HTTP {response.status_code}: {response.text[:200]}",
                    "postings": [],
                }

            try:
                payload = response.json()
            except ValueError as exc:
                return {
                    "ok": False,
                    "error": "malformed_json",
                    "message": f"Failed to parse Adzuna JSON response: {exc}",
                    "postings": [],
                }

            if not isinstance(payload, dict) or "results" not in payload:
                return {
                    "ok": False,
                    "error": "malformed_payload",
                    "message": "Adzuna response missing expected 'results' field.",
                    "postings": [],
                }

            raw_results = payload.get("results") or []
            if not isinstance(raw_results, list):
                raw_results = []

            enriched_postings = []
            for item in raw_results:
                if not isinstance(item, dict):
                    continue
                record = dict(item)
                record["_adzuna_country"] = normalized_country
                record["_query_what"] = what.strip()
                record["_query_where"] = where.strip()
                enriched_postings.append(record)

            return {
                "ok": True,
                "country": normalized_country,
                "page": safe_page,
                "what": what.strip(),
                "where": where.strip(),
                "total_available": payload.get("count", len(enriched_postings)),
                "returned_count": len(enriched_postings),
                "postings": enriched_postings,
            }

        except httpx.TimeoutException as exc:
            last_error = f"Adzuna request timed out: {exc}"
            logger.warning("%s (attempt %d/%d)", last_error, attempt, max_attempts)
            if attempt < max_attempts:
                time.sleep(0.5 * (2 ** (attempt - 1)))
                continue
            return {"ok": False, "error": "timeout", "message": last_error, "postings": []}

        except httpx.RequestError as exc:
            last_error = f"Network error calling Adzuna: {exc}"
            logger.warning("%s (attempt %d/%d)", last_error, attempt, max_attempts)
            if attempt < max_attempts:
                time.sleep(0.5 * (2 ** (attempt - 1)))
                continue
            return {"ok": False, "error": "network_error", "message": last_error, "postings": []}

    return {"ok": False, "error": "unknown", "message": last_error, "postings": []}


@tool
def search_jobs_adzuna(
    what: str,
    where: str = "",
    country: str = "us",
    page: int = 1,
    results_per_page: int = 50,
    max_days_old: int = 30,
    sort_by: Literal["relevance", "date", "salary"] = "relevance",
) -> str:
    """Search real job postings via the Adzuna Jobs API.

    Use this tool to fetch live job openings for a role and location.
    Arguments:
    - what: Job title or search keywords (e.g., "Data Analyst", "Backend Engineer").
    - where: City, state, or region within the country (e.g., "Bangalore", "Austin, TX").
    - country: Two-letter Adzuna country code ("us", "in", "gb", "ca", "au", "de", "sg", etc.).
    - page: 1-based pagination index (1..10). Use multiple pages to collect >50 postings.
    - results_per_page: Number of postings per page (up to 50).
    - max_days_old: Only include postings published within this many days (e.g., 30 or 60).
    - sort_by: Sort order ("relevance", "date", or "salary").
    Returns a JSON summary including counts and posting records.
    """
    result = execute_adzuna_search(
        what=what,
        where=where,
        country=country,
        page=page,
        results_per_page=results_per_page,
        max_days_old=max_days_old,
        sort_by=sort_by,
    )
    return json.dumps(result, ensure_ascii=False)
