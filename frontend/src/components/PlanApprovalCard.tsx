import React, { useState } from "react";
import { CheckCircle2, Edit3 } from "lucide-react";
import { PlanApprovalInterrupt } from "../types/brief";

interface PlanApprovalCardProps {
  interrupt: PlanApprovalInterrupt;
  loading: boolean;
  onApprove: (resumePayload: { approved: boolean; search_plan: Record<string, unknown> }) => void;
}

export const PlanApprovalCard: React.FC<PlanApprovalCardProps> = ({
  interrupt,
  loading,
  onApprove,
}) => {
  const [titlesText, setTitlesText] = useState(interrupt.search_plan.title_variants.join(", "));
  const [location, setLocation] = useState(interrupt.search_plan.location);
  const [maxDaysOld, setMaxDaysOld] = useState(interrupt.search_plan.max_days_old);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const variants = titlesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    onApprove({
      approved: true,
      search_plan: {
        ...interrupt.search_plan,
        title_variants: variants.length ? variants : interrupt.search_plan.title_variants,
        location: location.trim() || interrupt.search_plan.location,
        max_days_old: Number(maxDaysOld) || 30,
      },
    });
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border-2 border-indigo-200 bg-indigo-50/50 p-6 shadow-sm"
    >
      <div className="mb-4 flex items-start gap-3">
        <div className="rounded-lg bg-indigo-100 p-2 text-indigo-700">
          <Edit3 className="h-5 w-5" />
        </div>
        <div>
          <h3 className="text-base font-semibold text-slate-900">
            Review &amp; Approve Search Plan (Optional HITL Checkpoint)
          </h3>
          <p className="mt-0.5 text-sm text-slate-600">{interrupt.search_plan.strategy}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="md:col-span-2">
          <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-600">
            Title Variants (comma-separated)
          </label>
          <input
            type="text"
            value={titlesText}
            onChange={(e) => setTitlesText(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-600">
            Location ({interrupt.search_plan.country.toUpperCase()})
          </label>
          <input
            type="text"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-600">
            Recency Window (days)
          </label>
          <input
            type="number"
            min={1}
            max={180}
            value={maxDaysOld}
            onChange={(e) => setMaxDaysOld(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </div>
      </div>

      <div className="mt-5 flex justify-end">
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
        >
          <CheckCircle2 className="h-4 w-4" />
          {loading ? "Fetching Jobs..." : "Approve Plan & Fetch Postings"}
        </button>
      </div>
    </form>
  );
};
