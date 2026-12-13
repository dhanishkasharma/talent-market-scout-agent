import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, FileJson, FileText, AlertTriangle, CheckCircle2 } from "lucide-react";
import { getExportUrl } from "../api/client";
import { ConfidenceLevel, MarketBrief, MarketMetrics, OutlookRating } from "../types/brief";

interface BriefViewerProps {
  threadId: string;
  brief: MarketBrief;
  metrics?: MarketMetrics | null;
}

const OUTLOOK_STYLES: Record<OutlookRating, string> = {
  Favourable: "bg-emerald-100 text-emerald-800 border-emerald-200",
  Competitive: "bg-amber-100 text-amber-900 border-amber-200",
  "Hard to fill": "bg-rose-100 text-rose-800 border-rose-200",
};

const CONFIDENCE_STYLES: Record<ConfidenceLevel, string> = {
  High: "bg-emerald-100 text-emerald-800",
  Medium: "bg-amber-100 text-amber-900",
  Low: "bg-slate-200 text-slate-700",
};

function fmtCurrency(val: number | null | undefined, currency: string): string {
  if (val === null || val === undefined) return "N/A";
  return `${currency} ${Math.round(val).toLocaleString()}`;
}

export const BriefViewer: React.FC<BriefViewerProps> = ({ threadId, brief, metrics }) => {
  const currency = metrics?.target_currency || "USD";
  const skillsData = (metrics?.top_skills || []).slice(0, 10);
  const employerData = (metrics?.top_employers || []).slice(0, 8);

  return (
    <div className="space-y-6">
      {/* Header & Export Bar */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm md:flex-row md:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-xl font-bold text-slate-900">
              {brief.role_title} — {brief.location}
            </h2>
            <span
              className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
                OUTLOOK_STYLES[brief.hiring_outlook.rating]
              }`}
            >
              Outlook: {brief.hiring_outlook.rating}
            </span>
          </div>
          <p className="mt-1.5 text-sm text-slate-600">{brief.hiring_outlook.reason}</p>
        </div>

        <div className="flex shrink-0 items-center gap-2.5">
          <a
            href={getExportUrl(threadId, "json")}
            download
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <FileJson className="h-4 w-4 text-indigo-600" />
            Download JSON
          </a>
          <a
            href={getExportUrl(threadId, "markdown")}
            download
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <FileText className="h-4 w-4" />
            Download Markdown
          </a>
        </div>
      </div>

      {/* KPI Strip */}
      {metrics && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Relevant Postings
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {metrics.relevant_postings_count}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              From {metrics.total_fetched_unique} unique fetched
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Pay Disclosure Rate
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {metrics.salary_disclosure_pct}%
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {metrics.disclosed_salary_count} explicit / {metrics.relevant_postings_count} relevant
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Median Compensation
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {fmtCurrency(metrics.median_salary, currency)}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">Annualized ({currency})</p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Middle 50% (P25 – P75)
            </p>
            <p className="mt-1 text-lg font-bold text-slate-900">
              {metrics.p25_salary && metrics.p75_salary
                ? `${fmtCurrency(metrics.p25_salary, currency)} – ${Math.round(metrics.p75_salary).toLocaleString()}`
                : "Insufficient pay data"}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">Interquartile annual band</p>
          </div>
        </div>
      )}

      {/* Executive Summary & Recommendations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
          <h3 className="text-base font-semibold text-slate-900">Executive Summary</h3>
          <p className="mt-2 leading-relaxed text-sm text-slate-700">{brief.summary}</p>

          <h4 className="mt-6 text-sm font-semibold text-slate-900">
            Evidence-Backed Insights
          </h4>
          <div className="mt-3 space-y-3">
            {brief.insights.map((ins, i) => (
              <div key={i} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                    {ins.category}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">
                      {ins.evidence_count} postings
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                        CONFIDENCE_STYLES[ins.confidence]
                      }`}
                    >
                      {ins.confidence} Confidence
                    </span>
                  </div>
                </div>
                <p className="mt-1.5 text-sm font-medium text-slate-900">{ins.finding}</p>
                <p className="mt-1 text-xs text-slate-600">{ins.justification}</p>
                {ins.caveat && (
                  <p className="mt-1 flex items-center gap-1 text-xs text-amber-700">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    {ins.caveat}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            Recruiter Recommendations
          </h3>
          <dl className="mt-4 space-y-4 text-sm">
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Suggested Job Title
              </dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {brief.recommendations.suggested_title}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Target Salary Band
              </dt>
              <dd className="mt-1 font-semibold text-slate-900">
                {brief.recommendations.recommended_salary_band}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Top Skills to Lead With
              </dt>
              <dd className="mt-2 flex flex-wrap gap-1.5">
                {brief.recommendations.top_skills_to_lead_with.length > 0 ? (
                  brief.recommendations.top_skills_to_lead_with.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700"
                    >
                      {skill}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-slate-500">No dominant skills observed</span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                Rationale
              </dt>
              <dd className="mt-1 text-xs leading-relaxed text-slate-600">
                {brief.recommendations.reasoning}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Charts Row */}
      {(skillsData.length > 0 || employerData.length > 0) && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">
              Most-Requested Skills (Counted Once Per Posting)
            </h3>
            <div className="mt-4 h-72 w-full">
              {skillsData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={skillsData} layout="vertical" margin={{ left: 20, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
                    <YAxis
                      dataKey="skill"
                      type="category"
                      width={110}
                      tick={{ fontSize: 12 }}
                    />
                    <Tooltip formatter={(val: number) => [`${val} postings`, "Mentions"]} />
                    <Bar dataKey="count" fill="#4f46e5" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-slate-400">
                  No skills extracted from current sample.
                </div>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="text-base font-semibold text-slate-900">Top Hiring Employers</h3>
            <div className="mt-4 h-72 w-full">
              {employerData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={employerData} layout="vertical" margin={{ left: 20, right: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} />
                    <YAxis
                      dataKey="company"
                      type="category"
                      width={130}
                      tick={{ fontSize: 12 }}
                    />
                    <Tooltip formatter={(val: number) => [`${val} postings`, "Openings"]} />
                    <Bar dataKey="count" fill="#0d9488" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-slate-400">
                  No named employers found in current sample.
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Run Notes Audit */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-slate-900">Run Notes &amp; Audit Trail</h3>
          <span className="inline-flex items-center gap-1 text-xs text-slate-500">
            <Download className="h-3.5 w-3.5" />
            Retries used: {brief.run_notes.retries_used}/2
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 text-xs text-slate-600 md:grid-cols-2">
          <div>
            <p className="font-semibold text-slate-800">Clarification Q&amp;A</p>
            {brief.run_notes.questions_asked.length > 0 ? (
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {brief.run_notes.questions_asked.map((q) => (
                  <li key={q}>
                    <span className="font-medium">{q}</span> →{" "}
                    {brief.run_notes.answers_given[q] || "(no direct answer)"}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-slate-500">None — request passed clarity validation directly.</p>
            )}
          </div>

          <div>
            <p className="font-semibold text-slate-800">Assumptions &amp; Data Limitations</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {[...brief.run_notes.assumptions, ...brief.run_notes.salary_data_limitations].map(
                (note, idx) => (
                  <li key={idx}>{note}</li>
                )
              )}
            </ul>
            {brief.run_notes.api_warnings.length > 0 && (
              <div className="mt-2 rounded border border-amber-200 bg-amber-50 p-2 text-amber-800">
                <p className="font-semibold">API / Execution Warnings:</p>
                <ul className="list-disc pl-4">
                  {brief.run_notes.api_warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
