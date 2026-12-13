import React, { useState } from "react";
import { Search, SlidersHorizontal } from "lucide-react";
import { HiringRequestPayload, WorkMode } from "../types/brief";

interface IntakeFormProps {
  loading: boolean;
  onSubmit: (payload: HiringRequestPayload) => void;
}

export const IntakeForm: React.FC<IntakeFormProps> = ({ loading, onSubmit }) => {
  const [role, setRole] = useState("");
  const [location, setLocation] = useState("");
  const [seniority, setSeniority] = useState("");
  const [workMode, setWorkMode] = useState<string>("");
  const [currency, setCurrency] = useState("");
  const [enablePlanApproval, setEnablePlanApproval] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!role.trim() || !location.trim()) return;
    onSubmit({
      role: role.trim(),
      location: location.trim(),
      seniority: seniority.trim() || null,
      work_mode: (workMode as WorkMode) || null,
      currency: currency.trim().toUpperCase() || null,
      enable_plan_approval: enablePlanApproval,
      user_id: "recruiter-ui",
    });
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <div className="mb-5 flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">New Market Scout Request</h2>
          <p className="text-sm text-slate-500">
            Enter a target role and location. Ambiguous requests will pause for quick clarification.
          </p>
        </div>
        <SlidersHorizontal className="h-5 w-5 text-slate-400" />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="role" className="mb-1.5 block text-sm font-medium text-slate-700">
            Job Title / Role <span className="text-rose-500">*</span>
          </label>
          <input
            id="role"
            type="text"
            required
            value={role}
            onChange={(e) => setRole(e.target.value)}
            placeholder="e.g. Data Analyst or Engineer"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>

        <div>
          <label htmlFor="location" className="mb-1.5 block text-sm font-medium text-slate-700">
            Target Location <span className="text-rose-500">*</span>
          </label>
          <input
            id="location"
            type="text"
            required
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="e.g. Bangalore or Texas"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>

        <div>
          <label htmlFor="seniority" className="mb-1.5 block text-sm font-medium text-slate-700">
            Seniority (Optional)
          </label>
          <select
            id="seniority"
            value={seniority}
            onChange={(e) => setSeniority(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          >
            <option value="">Any / Not specified</option>
            <option value="Junior">Junior</option>
            <option value="Mid">Mid-level</option>
            <option value="Senior">Senior</option>
            <option value="Staff">Staff / Lead</option>
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="workMode" className="mb-1.5 block text-sm font-medium text-slate-700">
              Work Mode
            </label>
            <select
              id="workMode"
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            >
              <option value="">Any</option>
              <option value="onsite">On-site</option>
              <option value="hybrid">Hybrid</option>
              <option value="remote">Remote</option>
            </select>
          </div>

          <div>
            <label htmlFor="currency" className="mb-1.5 block text-sm font-medium text-slate-700">
              Target Currency
            </label>
            <input
              id="currency"
              type="text"
              maxLength={3}
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              placeholder="Auto (USD/INR)"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase text-slate-900 placeholder:normal-case placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>
      </div>

      <div className="mt-4 flex flex-col justify-between gap-4 border-t border-slate-100 pt-4 sm:flex-row sm:items-center">
        <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={enablePlanApproval}
            onChange={(e) => setEnablePlanApproval(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
          />
          Pause to review &amp; edit Search Plan before fetching jobs
        </label>

        <button
          type="submit"
          disabled={loading || !role.trim() || !location.trim()}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Search className="h-4 w-4" />
          {loading ? "Analyzing Market..." : "Start Market Analysis"}
        </button>
      </div>
    </form>
  );
};
