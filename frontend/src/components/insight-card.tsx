"use client";

import { useState } from "react";
import { BrainCircuit, ChevronDown, X } from "lucide-react";
import type { Insight } from "@/lib/types";
import { useMoney } from "@/lib/format";
import { Badge } from "@/components/ui";

const REC: Record<string, { label: string; tone: "rose" | "orange" | "sky" | "green" | "violet" }> = {
  cancel: { label: "Consider cancelling", tone: "rose" },
  pause: { label: "Consider pausing", tone: "orange" },
  downgrade: { label: "Consider a cheaper plan", tone: "sky" },
  review: { label: "Worth reviewing", tone: "violet" },
  keep: { label: "Keep", tone: "green" },
};

const METHOD: Record<string, string> = {
  rule: "Rule-based on your data",
  isolation_forest: "Isolation Forest (unsupervised ML)",
  linear_regression: "Linear regression (ML trend fit)",
};

export function InsightCard({ insight, onDismiss }: { insight: Insight; onDismiss?: (id: number) => void }) {
  const { fmt } = useMoney();
  const [open, setOpen] = useState(false);
  const rec = REC[insight.recommendation] ?? REC.review;
  return (
    <div className="rounded-xl border border-white/[0.07] bg-[#171825] p-4 transition-colors hover:border-violet-400/20">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-lg bg-violet-500/10 p-2 text-violet-300">
          <BrainCircuit size={17} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-medium text-gray-100">{insight.title}</p>
            <Badge tone={rec.tone}>{rec.label}</Badge>
          </div>
          <p className="mt-2 text-sm leading-6 text-gray-400">{insight.explanation}</p>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-gray-500">
            {insight.monthly_savings > 0 && (
              <span className="font-semibold text-emerald-400">Could save {fmt(insight.monthly_savings)}/mo · {fmt(insight.monthly_savings * 12)}/yr</span>
            )}
            <button onClick={() => setOpen((o) => !o)} className="inline-flex items-center gap-1 hover:text-gray-300" aria-expanded={open}>
              Why this? <ChevronDown size={13} className={`transition-transform ${open ? "rotate-180" : ""}`} />
            </button>
          </div>
          {open && (
            <div className="fade-up mt-3 rounded-lg bg-black/20 p-3 text-xs leading-5 text-gray-400">
              <p>
                <span className="text-gray-300">Method:</span> {METHOD[insight.method] ?? insight.method}
              </p>
              <p>
                <span className="text-gray-300">Confidence:</span> {Math.round(insight.confidence * 100)}%
                {insight.confidence < 0.5 && " — low, treat as a prompt to check, not a conclusion."}
              </p>
            </div>
          )}
        </div>
        {onDismiss && (
          <button onClick={() => onDismiss(insight.id)} aria-label="Dismiss insight" title="Dismiss" className="rounded-lg p-1.5 text-gray-600 hover:bg-white/[0.06] hover:text-gray-300">
            <X size={15} />
          </button>
        )}
      </div>
    </div>
  );
}
