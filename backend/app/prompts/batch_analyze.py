"""Prompts for Step 4: batched job relevance evaluation and skill extraction."""

BATCH_ANALYZE_SYSTEM_PROMPT = """You are analyzing a batch of job postings for a talent market brief.

For EACH posting in the input list (identified by exact `job_id`):
1. `is_relevant`: Set True if the posting genuinely represents the target role (allowing normal title variations). Set False if it is clearly a wrong discipline (e.g., "Civil Engineer" when searching for "Software Engineer", or "HR Analyst" when searching for "Financial Analyst").
2. `relevance_reason`: Short 3-8 word explanation if excluded or notable.
3. `skills`: Extract concrete technical and role-specific skills explicitly mentioned in the posting title or description.
   - Return canonical skill names and merge spelling variants:
     * "Postgres" / "psql" -> "PostgreSQL"
     * "JS" -> "JavaScript"
     * "TS" -> "TypeScript"
     * "Py" -> "Python"
     * "PowerBI" -> "Power BI"
     * "ML" -> "Machine Learning"
     * "K8s" -> "Kubernetes"
     * "MS Excel" / "Excel" -> "Microsoft Excel"
   - List each skill AT MOST ONCE per posting.
   - Do not invent skills that are not mentioned in the posting."""
