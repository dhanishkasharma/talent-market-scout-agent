import { useEffect, useState } from "react";
import { Briefcase, AlertCircle } from "lucide-react";
import { fetchHealth, resumeScoutRun, startScoutRun } from "./api/client";
import { BriefViewer } from "./components/BriefViewer";
import { ClarifyCard } from "./components/ClarifyCard";
import { IntakeForm } from "./components/IntakeForm";
import { PlanApprovalCard } from "./components/PlanApprovalCard";
import { RunTimeline } from "./components/RunTimeline";
import { HealthResponse, HiringRequestPayload, RunResponse } from "./types/brief";

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [run, setRun] = useState<RunResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const handleStart = async (payload: HiringRequestPayload) => {
    setLoading(true);
    setError(null);
    setRun(null);
    try {
      const res = await startScoutRun(payload);
      setRun(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start analysis.");
    } finally {
      setLoading(false);
    }
  };

  const handleResume = async (resumeData: unknown) => {
    if (!run?.thread_id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await resumeScoutRun(run.thread_id, resumeData);
      setRun(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resume analysis.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Briefcase className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-900">Talent Market Scout</h1>
              <p className="text-xs text-slate-500">
                Human-in-the-Loop LangGraph Hiring Intelligence
              </p>
            </div>
          </div>

          {health && (
            <div className="hidden items-center gap-2 text-xs sm:flex">
              <span
                className={`rounded-full px-2.5 py-1 font-medium ${
                  health.llm_configured
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-amber-50 text-amber-700"
                }`}
              >
                LLM ({health.llm_provider}): {health.llm_configured ? "Ready" : "Key missing"}
              </span>
              <span
                className={`rounded-full px-2.5 py-1 font-medium ${
                  health.adzuna_configured
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-amber-50 text-amber-700"
                }`}
              >
                Adzuna: {health.adzuna_configured ? "Ready" : "Keys missing"}
              </span>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6">
        <IntakeForm loading={loading} onSubmit={handleStart} />

        {(loading || run) && (
          <RunTimeline
            loading={loading}
            status={run?.status ?? "idle"}
            executionStatus={run?.execution_status}
            retryCount={run?.retry_count ?? 0}
          />
        )}

        {error && (
          <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Execution Error</p>
              <p className="mt-0.5">{error}</p>
            </div>
          </div>
        )}

        {run?.status === "interrupted" &&
          run.interrupt_payload?.type === "clarification" && (
            <ClarifyCard
              interrupt={run.interrupt_payload}
              threadId={run.thread_id}
              loading={loading}
              onResume={handleResume}
            />
          )}

        {run?.status === "interrupted" &&
          run.interrupt_payload?.type === "plan_approval" && (
            <PlanApprovalCard
              interrupt={run.interrupt_payload}
              loading={loading}
              onApprove={handleResume}
            />
          )}

        {run?.status === "completed" && run.market_brief && (
          <BriefViewer
            threadId={run.thread_id}
            brief={run.market_brief}
            metrics={run.metrics}
          />
        )}
      </main>
    </div>
  );
}
