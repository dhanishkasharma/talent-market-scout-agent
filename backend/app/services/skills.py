"""Skill canonicalization and fallback extraction utilities."""

import re

# Canonical synonym mapping (lowercase alias -> standard display form)
SKILL_SYNONYMS: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "psql": "PostgreSQL",
    "mysql": "MySQL",
    "sql server": "SQL Server",
    "mssql": "SQL Server",
    "t-sql": "SQL",
    "tsql": "SQL",
    "sql": "SQL",
    "nosql": "NoSQL",
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "reactjs": "React",
    "react.js": "React",
    "react": "React",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "node": "Node.js",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "ms excel": "Microsoft Excel",
    "excel": "Microsoft Excel",
    "microsoft excel": "Microsoft Excel",
    "tableau": "Tableau",
    "looker": "Looker",
    "qlik": "Qlik",
    "r": "R",
    "sas": "SAS",
    "spss": "SPSS",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scikit-learn": "scikit-learn",
    "sklearn": "scikit-learn",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "AI",
    "llm": "LLMs",
    "llms": "LLMs",
    "genai": "Generative AI",
    "generative ai": "Generative AI",
    "nlp": "NLP",
    "etl": "ETL",
    "elt": "ELT",
    "dbt": "dbt",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
    "spark": "Apache Spark",
    "pyspark": "Apache Spark",
    "apache spark": "Apache Spark",
    "kafka": "Apache Kafka",
    "snowflake": "Snowflake",
    "bigquery": "BigQuery",
    "redshift": "Amazon Redshift",
    "databricks": "Databricks",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "Google Cloud",
    "google cloud": "Google Cloud",
    "google cloud platform": "Google Cloud",
    "azure": "Microsoft Azure",
    "microsoft azure": "Microsoft Azure",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "terraform": "Terraform",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "git": "Git",
    "github": "GitHub",
    "java": "Java",
    "c#": "C#",
    "csharp": "C#",
    "c++": "C++",
    "cpp": "C++",
    "golang": "Go",
    "go": "Go",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "spring boot": "Spring Boot",
    "graphql": "GraphQL",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful": "REST APIs",
    "statistics": "Statistics",
    "statistical analysis": "Statistics",
    "a/b testing": "A/B Testing",
    "ab testing": "A/B Testing",
    "data visualization": "Data Visualization",
    "data visualisation": "Data Visualization",
    "data modeling": "Data Modeling",
    "data modelling": "Data Modeling",
    "stakeholder management": "Stakeholder Management",
    "agile": "Agile",
    "jira": "Jira",
    "linux": "Linux",
}

# Precompiled regex patterns for deterministic fallback extraction
_FALLBACK_PATTERNS: list[tuple[re.Pattern[str], str]] = []
for _alias, _canon in sorted(SKILL_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
    if len(_alias) <= 1 and _alias not in {"r"}:
        continue
    escaped = re.escape(_alias)
    pattern = re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE)
    _FALLBACK_PATTERNS.append((pattern, _canon))


def canonicalize_skill(raw_skill: str) -> str:
    """Normalize a single skill string, merging common spelling variants."""
    cleaned = re.sub(r"\s+", " ", (raw_skill or "").strip())
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in SKILL_SYNONYMS:
        return SKILL_SYNONYMS[lowered]
    return cleaned


def canonicalize_skills(raw_skills: list[str]) -> list[str]:
    """Deduplicate and canonicalize a list of skills for a single posting."""
    seen: set[str] = set()
    result: list[str] = []
    for item in raw_skills:
        canon = canonicalize_skill(item)
        if canon and canon.lower() not in seen:
            seen.add(canon.lower())
            result.append(canon)
    return result


def extract_skills_rule_based(text: str) -> list[str]:
    """Deterministic fallback skill extractor used only if an LLM batch call fails."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern, canon in _FALLBACK_PATTERNS:
        if canon.lower() in seen:
            continue
        if pattern.search(text):
            seen.add(canon.lower())
            found.append(canon)
    return found[:20]
