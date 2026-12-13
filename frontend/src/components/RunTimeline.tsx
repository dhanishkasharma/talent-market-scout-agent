import React from "react";
import { Check, Clock, PauseCircle } from "lucide-react";

const STAGES = [
  { key: "intake", label: "Intake" },
  { key: "clarification", label: "Clarification" },
  { key: "planning", label: "Planning" },
  { key: "fetching", label: "Fetching" },
  { key: "normalization", label: "Normalization" },
  { key: "analysis", label: "Analysis" },
  { key: "brief", label: "Market Brief" },
];

interface RunTimelineProps {
  loading: boolean;
  status: "idle" | "interrupted" | "completed";
  executionStatus?: string;
  retryCount?: number;
}

function getActiveIndex(status: string, executionStatus?: string, loading?: boolean): number {
  if (status === "completed") return STAGES.length;
  if (status === "interrupted") {
    if (executionStatus === "plan_created") return 2;
    return 1;
  }
  if (loading) return 3;
  return 0;
}

export const RunTimeline: React.FC<RunTimelineProps> = ({
  loading,
  status,
  executionStatus,
  retryCount = 0,
}) => {
  const activeIdx = getActiveIndex(status, executionStatus, loading);

  return (
    <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          LangGraph Execution Pipeline
        </span>
        <div className="flex items-center gap-3 text-xs">
          {retryCount > 0 && (
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700">
              Broadening Retries: {retryCount}/2
            </span>
          )}
          <span className="font-medium text-slate-600">
            {loading
              ? "Running graph..."
              : status === "interrupted"
              ? "Paused at human-in-the-loop checkpoint"
              : status === "completed"
              ? "Completed"
              : "Ready"}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-7">
        {STAGES.map((stage, idx) => {
          const isDone = idx < activeIdx;
          const isPausedHere = status === "interrupted" && idx === activeIdx;
          const isRunningHere = loading && idx === activeIdx;

          return (
            <div
              key={stage.key}
              className={`flex items-center gap-2 rounded-lg border px-2.5 py-2 text-xs font-medium ${
                isDone
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : isPausedHere
                  ? "border-amber-300 bg-amber-50 text-amber-800"
                  : isRunningHere
                  ? "border-indigo-300 bg-indigo-50 text-indigo-800"
                  : "border-slate-200 bg-slate-50 text-slate-500"
              }`}
            >
              {isDone ? (
                <Check className="h-3.5 w-3.5 shrink-0" />
              ) : isPausedHere ? (
                <PauseCircle className="h-3.5 w-3.5 shrink-0" />
              ) : (
                <Clock className="h-3.5 w-3.5 shrink-0" />
              )}
              <span className="truncate">{stage.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
