"use client";

import { ArrowRight, BrainCircuit, X } from "lucide-react";
import type { Insight } from "@/lib/types";
import { useMoney } from "@/lib/format";
import { Badge } from "@/components/ui";

const REC: Record<string, { label: string; tone: "rose" | "orange" | "sky" | "green" | "violet" }> = {
  cancel: { label: "Consider cancelling", tone: "rose" },
  pause: { label: "Consider pausing", tone: "orange" },
  downgrade: { label: "Consider a cheaper plan", tone: "sky" },
  review: { label: "Worth reviewing", tone: "violet" },
  keep: { label: "Opportunity", tone: "green" },
};

const METHOD: Record<string, string> = {
  rule: "Rule-based on your data",
  isolation_forest: "Isolation Forest (unsupervised ML)",
  linear_regression: "Linear regression (ML trend fit)",
};

const BASIS: Record<string, string> = {
  your_data: "calculated from your own charges",
  estimate: "estimate - based on an assumption",
};

export function InsightCard({ insight, onDismiss, compact = false }: { insight: Insight; onDismiss?: (id: number) => void; compact?: boolean }) {
  const { fmt } = useMoney();
  const rec = REC[insight.recommendation] ?? REC.review;
  const supporting = insight.data?.supporting ?? [];
  const action = insight.data?.action;
  const basis = insight.data?.savings_basis;
  const pct = Math.round(insight.confidence * 100);

  return (
    <article className="rounded-xl border border-white/[0.07] bg-[#171825] p-4 transition-colors hover:border-violet-400/20">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-lg bg-violet-500/10 p-2 text-violet-300">
          <BrainCircuit size={17} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="font-medium text-gray-100">{insight.title}</h4>
            <Badge tone={rec.tone}>{rec.label}</Badge>
          </div>
          <p className="mt-2 text-sm leading-6 text-gray-400">{insight.explanation}</p>

          {!compact && supporting.length > 0 && (
            <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {supporting.map((s) => (
                <div key={s.label} className="rounded-lg bg-black/20 px-3 py-2">
                  <dt className="text-[11px] text-gray-500">{s.label}</dt>
                  <dd className="mt-0.5 text-sm font-medium text-gray-200">{s.value}</dd>
                </div>
              ))}
            </dl>
          )}

          {action && (
            <p className="mt-3 flex items-start gap-2 text-sm text-violet-200">
              <ArrowRight size={15} className="mt-1 shrink-0" />
              <span>
                <span className="font-medium">Suggested action:</span> {action}
              </span>
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-gray-500">
            {insight.monthly_savings > 0 && (
              <span className={`font-semibold ${basis === "your_data" ? "text-emerald-400" : "text-amber-300"}`}>
                {basis === "estimate" ? "Possible saving ~" : "Could save "}
                {fmt(insight.monthly_savings)}/mo · {fmt(insight.monthly_savings * 12)}/yr
                {basis && BASIS[basis] ? <span className="ml-1 font-normal text-gray-500">({BASIS[basis]})</span> : null}
              </span>
            )}
            <span title="How this insight was produced">{METHOD[insight.method] ?? insight.method}</span>
            <span title="How sure Worthly is. Below 50% means treat it as a prompt to check, not a conclusion.">
              Confidence {pct}%{insight.confidence < 0.5 ? " (low)" : ""}
            </span>
          </div>
        </div>
        {onDismiss && (
          <button onClick={() => onDismiss(insight.id)} aria-label="Dismiss insight" title="Dismiss" className="rounded-lg p-1.5 text-gray-600 hover:bg-white/[0.06] hover:text-gray-300">
            <X size={15} />
          </button>
        )}
      </div>
    </article>
  );
}
