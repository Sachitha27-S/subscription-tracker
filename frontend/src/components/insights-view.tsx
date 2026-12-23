"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { BrainCircuit, CheckCircle2, CircleDashed, RefreshCw } from "lucide-react";
import { post } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { useMoney } from "@/lib/format";
import type { Insight, InsightSavings, Readiness } from "@/lib/types";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Skeleton } from "@/components/ui";
import { InsightCard } from "@/components/insight-card";

export function InsightsView() {
  const { fmt } = useMoney();
  const { data, error, loading, reload, setData } = useGet<Insight[]>("/insights");
  const status = useGet<Readiness>("/insights/status");
  const savings = useGet<InsightSavings>("/insights/savings");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");

  const items = useMemo(() => (data ?? []).filter((i) => filter === "all" || i.recommendation === filter), [data, filter]);

  async function refresh() {
    setBusy(true);
    setActionError(null);
    try {
      setData(await post<Insight[]>("/insights/refresh"));
      await Promise.all([status.reload(), savings.reload()]);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not refresh");
    } finally {
      setBusy(false);
    }
  }

  async function dismiss(id: number) {
    try {
      await post(`/insights/${id}/dismiss`);
      setData((data ?? []).filter((i) => i.id !== id));
      savings.reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not dismiss");
    }
  }

  const noSubs = status.data && status.data.active_subscriptions === 0 && status.data.transactions === 0;

  return (
    <div className="fade-up">
      <PageHeader
        title="Smart insights"
        subtitle="Computed from your own subscriptions, transactions, usage and goals, and refreshed automatically whenever they change. Each one shows its evidence."
        action={
          <Button variant="outline" onClick={refresh} loading={busy}>
            <RefreshCw size={15} /> Re-analyse
          </Button>
        }
      />
      {(error || actionError) && <ErrorBox message={(error || actionError)!} onRetry={error ? reload : undefined} />}

      {loading && !data ? (
        <Skeleton className="h-72" />
      ) : (
        <div className="grid gap-6 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter by recommendation">
              {[["all", "All"], ["cancel", "Cancel"], ["downgrade", "Downgrade"], ["pause", "Pause"], ["review", "Review"], ["keep", "Opportunities"]].map(([k, l]) => (
                <button
                  key={k}
                  role="tab"
                  aria-selected={filter === k}
                  onClick={() => setFilter(k)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs transition ${filter === k ? "border-violet-400/40 bg-violet-500/15 text-violet-200" : "border-white/[0.09] text-gray-400 hover:text-white"}`}
                >
                  {l}
                </button>
              ))}
            </div>
            {items.length === 0 ? (
              noSubs ? (
                <EmptyState
                  icon={<BrainCircuit size={26} />}
                  title="Nothing to analyse yet"
                  body="Worthly builds insights from your own data. Import a bank statement or add subscriptions, and log your usage, to get started."
                  action={
                    <div className="flex flex-wrap justify-center gap-3">
                      <Link href="/import" className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white">Import a CSV</Link>
                      <Link href="/subscriptions" className="rounded-xl border border-white/[0.09] px-5 py-3 text-sm text-gray-300 hover:bg-white/[0.04]">Add subscriptions</Link>
                    </div>
                  }
                />
              ) : (
                <EmptyState
                  icon={<BrainCircuit size={26} />}
                  title={filter === "all" ? "No concerns found" : "No insights of this type"}
                  body="Based on the data Worthly has, nothing looks wasteful. That's a conclusion about what's been recorded, not a guarantee: see which analyses still need data on the right."
                />
              )
            ) : (
              items.map((i) => <InsightCard key={i.id} insight={i} onDismiss={dismiss} />)
            )}
          </div>

          <div className="space-y-6">
            <Card holo>
              <p className="text-sm text-gray-400">Savings found</p>
              <p className="mt-2 text-3xl font-bold text-emerald-400">
                {fmt((savings.data?.verified_annual ?? 0))}
                <span className="text-base font-normal text-gray-500"> /yr</span>
              </p>
              <p className="mt-1 text-xs text-gray-500">Calculated from your own charges (e.g. cancelling something unused).</p>
              {(savings.data?.estimated_annual ?? 0) > 0 && (
                <p className="mt-3 rounded-lg bg-amber-500/[0.07] p-3 text-xs leading-5 text-amber-200">
                  Plus up to ~{fmt(savings.data!.estimated_annual)}/yr that is only an <strong>estimate</strong> (assumes cheaper plans; not a quote). It is not included above.
                </p>
              )}
              <p className="mt-3 text-xs leading-5 text-gray-600">Each subscription is counted once, even if several insights mention it.</p>
            </Card>

            <Card>
              <h3 className="mb-3 font-semibold">What Worthly can analyse</h3>
              <ul className="space-y-3">
                {status.data?.checks.map((c) => (
                  <li key={c.key} className="flex gap-2.5 text-xs leading-5">
                    {c.ready ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-400" /> : <CircleDashed size={16} className="mt-0.5 shrink-0 text-gray-500" />}
                    <div>
                      <p className={c.ready ? "text-gray-200" : "text-gray-400"}>{c.label}</p>
                      <p className="text-gray-500">{c.detail}</p>
                    </div>
                  </li>
                )) ?? <Skeleton className="h-24" />}
              </ul>
              <p className="mt-4 text-[11px] leading-5 text-gray-600">
                Nothing is pre-trained and nothing is guessed: when data is missing, the analysis is skipped rather than invented.
              </p>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
