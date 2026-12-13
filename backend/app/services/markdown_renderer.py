"""Deterministic Markdown renderer from a validated MarketBrief Pydantic model."""

from app.schemas.brief import MarketBrief


def render_brief_markdown(brief: MarketBrief) -> str:
    """Render a MarketBrief into clean, human-readable Markdown.

    Deterministically derived from the Pydantic model so JSON and Markdown
    never drift out of sync.
    """
    lines: list[str] = [
        f"# Talent Market Brief: {brief.role_title} — {brief.location}",
        "",
        "## 1. Summary",
        brief.summary.strip(),
        "",
        "## 2. Hiring Outlook",
        f"**{brief.hiring_outlook.rating}** — {brief.hiring_outlook.reason.strip()}",
        "",
        "## 3. Market Insights",
    ]

    for idx, insight in enumerate(brief.insights, start=1):
        lines.append(
            f"{idx}. **[{insight.confidence} Confidence | {insight.evidence_count} postings] "
            f"{insight.category}:** {insight.finding.strip()}"
        )
        lines.append(f"   - *Justification:* {insight.justification.strip()}")
        if insight.caveat:
            lines.append(f"   - *Caveat:* {insight.caveat.strip()}")

    lines.extend(
        [
            "",
            "## 4. Recommendations",
            f"- **Suggested Job Title:** {brief.recommendations.suggested_title}",
            f"- **Recommended Salary Band:** {brief.recommendations.recommended_salary_band}",
            (
                "- **Top Skills to Lead With:** "
                + (", ".join(brief.recommendations.top_skills_to_lead_with) or "Insufficient posting evidence")
            ),
            f"- **Rationale:** {brief.recommendations.reasoning.strip()}",
            "",
            "## 5. Run Notes",
            f"- **Postings Fetched (Unique):** {brief.run_notes.postings_fetched}",
            f"- **Relevant Postings Analysed:** {brief.run_notes.postings_analysed}",
            f"- **Search Broadening Retries Used:** {brief.run_notes.retries_used}",
        ]
    )

    if brief.run_notes.questions_asked:
        lines.append("- **Clarifying Questions Asked:**")
        for q in brief.run_notes.questions_asked:
            ans = brief.run_notes.answers_given.get(q, "(no direct answer provided)")
            lines.append(f"  - *{q}* → {ans}")
    else:
        lines.append("- **Clarifying Questions Asked:** None (request was clear)")

    if brief.run_notes.search_queries_used:
        lines.append("- **Search Queries Used:** " + "; ".join(brief.run_notes.search_queries_used))

    if brief.run_notes.assumptions:
        lines.append("- **Assumptions Made:**")
        for item in brief.run_notes.assumptions:
            lines.append(f"  - {item}")

    if brief.run_notes.salary_data_limitations:
        lines.append("- **Salary Data Limitations:**")
        for item in brief.run_notes.salary_data_limitations:
            lines.append(f"  - {item}")

    if brief.run_notes.api_warnings:
        lines.append("- **API / Execution Warnings:**")
        for item in brief.run_notes.api_warnings:
            lines.append(f"  - {item}")

    if brief.run_notes.other_notes:
        lines.append("- **Additional Notes:**")
        for item in brief.run_notes.other_notes:
            lines.append(f"  - {item}")

    lines.append("")
    return "\n".join(lines)
