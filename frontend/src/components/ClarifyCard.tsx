import React, { useState } from "react";
import { HelpCircle, Send } from "lucide-react";
import { ClarificationInterrupt } from "../types/brief";

interface ClarifyCardProps {
  interrupt: ClarificationInterrupt;
  threadId: string;
  loading: boolean;
  onResume: (answers: Record<string, string>) => void;
}

export const ClarifyCard: React.FC<ClarifyCardProps> = ({
  interrupt,
  threadId,
  loading,
  onResume,
}) => {
  const [answers, setAnswers] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {};
    interrupt.questions.forEach((q) => {
      initial[q] = "";
    });
    return initial;
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onResume(answers);
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border-2 border-amber-300 bg-amber-50/60 p-6 shadow-sm"
    >
      <div className="mb-4 flex items-start gap-3">
        <div className="rounded-lg bg-amber-100 p-2 text-amber-700">
          <HelpCircle className="h-5 w-5" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900">
              Clarification Required (Agent Paused)
            </h3>
            <span className="rounded-full bg-amber-200 px-2.5 py-0.5 text-xs font-medium text-amber-900">
              Thread {threadId.slice(0, 8)}
            </span>
          </div>
          <p className="mt-0.5 text-sm text-slate-600">
            Your request for <span className="font-medium">{interrupt.role}</span> in{" "}
            <span className="font-medium">{interrupt.location}</span> is broad. Answer below to resume from this checkpoint.
          </p>
        </div>
      </div>

      <div className="space-y-4">
        {interrupt.questions.map((question, idx) => (
          <div key={question}>
            <label
              htmlFor={`clarify-q-${idx}`}
              className="mb-1.5 block text-sm font-medium text-slate-800"
            >
              {idx + 1}. {question}
            </label>
            <input
              id={`clarify-q-${idx}`}
              type="text"
              value={answers[question] ?? ""}
              onChange={(e) =>
                setAnswers((prev) => ({ ...prev, [question]: e.target.value }))
              }
              placeholder="Enter specific answer (or 'any' to use sensible defaults)"
              className="w-full rounded-lg border border-amber-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        ))}
      </div>

      <div className="mt-5 flex justify-end">
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-amber-700 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          {loading ? "Resuming..." : "Submit Answers & Resume"}
        </button>
      </div>
    </form>
  );
};
