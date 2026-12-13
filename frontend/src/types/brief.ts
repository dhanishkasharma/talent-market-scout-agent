export type WorkMode = "remote" | "onsite" | "hybrid" | "any";
export type ConfidenceLevel = "High" | "Medium" | "Low";
export type OutlookRating = "Favourable" | "Competitive" | "Hard to fill";

export interface HiringRequestPayload {
  role: string;
  location: string;
  seniority?: string | null;
  work_mode?: WorkMode | null;
  currency?: string | null;
  enable_plan_approval?: boolean;
  user_id?: string;
}

export interface SearchPlan {
  primary_role: string;
  title_variants: string[];
  location: string;
  country: string;
  seniority?: string | null;
  work_mode?: string | null;
  max_days_old: number;
  target_postings: number;
  strategy: string;
}

export interface ClarificationInterrupt {
  type: "clarification";
  role: string;
  location: string;
  questions: string[];
}

export interface PlanApprovalInterrupt {
  type: "plan_approval";
  search_plan: SearchPlan;
}

export type InterruptPayload = ClarificationInterrupt | PlanApprovalInterrupt;

export interface EmployerCount {
  company: string;
  count: number;
  share_pct: number;
}

export interface SkillCount {
  skill: string;
  count: number;
  share_pct: number;
}

export interface MarketMetrics {
  total_fetched_unique: number;
  relevant_postings_count: number;
  recency_counts: Record<string, number>;
  top_employers: EmployerCount[];
  target_currency: string;
  salary_period: string;
  disclosed_salary_count: number;
  predicted_salary_count: number;
  salary_disclosure_pct: number;
  min_salary: number | null;
  max_salary: number | null;
  p25_salary: number | null;
  median_salary: number | null;
  p75_salary: number | null;
  excluded_salary_reasons: Record<string, number>;
  fx_rate_notes: string[];
  top_skills: SkillCount[];
}

export interface MarketInsight {
  category: "Demand" | "Compensation" | "Skills" | "Market Dynamics";
  finding: string;
  confidence: ConfidenceLevel;
  evidence_count: number;
  justification: string;
  caveat?: string | null;
}

export interface MarketRecommendations {
  suggested_title: string;
  recommended_salary_band: string;
  top_skills_to_lead_with: string[];
  reasoning: string;
}

export interface HiringOutlook {
  rating: OutlookRating;
  reason: string;
}

export interface RunNotes {
  questions_asked: string[];
  answers_given: Record<string, string>;
  search_queries_used: string[];
  postings_fetched: number;
  postings_analysed: number;
  retries_used: number;
  assumptions: string[];
  api_warnings: string[];
  salary_data_limitations: string[];
  other_notes: string[];
}

export interface MarketBrief {
  role_title: string;
  location: string;
  summary: string;
  insights: MarketInsight[];
  recommendations: MarketRecommendations;
  hiring_outlook: HiringOutlook;
  run_notes: RunNotes;
}

export interface RunResponse {
  thread_id: string;
  status: "interrupted" | "completed";
  execution_status: string;
  interrupt_payload?: InterruptPayload | null;
  retry_count: number;
  postings_count: number;
  run_notes: string[];
  error_log: string[];
  metrics?: MarketMetrics | null;
  market_brief?: MarketBrief | null;
  brief_markdown?: string | null;
}

export interface HealthResponse {
  status: string;
  llm_provider: string;
  llm_configured: boolean;
  adzuna_configured: boolean;
  min_postings_threshold: number;
  batch_size: number;
}
