"use client";

import { useMemo, useState } from "react";
import { BrainCircuit, RefreshCw } from "lucide-react";
import { post } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { useMoney } from "@/lib/format";
import type { Insight } from "@/lib/types";
import { Button, Card, EmptyState, ErrorBox, PageHeader, Skeleton } from "@/components/ui";
import { InsightCard } from "@/components/insight-card";

export function InsightsView({
  title,
  subtitle,
  kinds,
  emptyBody,
}: {
  title: string;
  subtitle: string;
  kinds?: string[];
  emptyBody: string;
}) {
  const { fmt } = useMoney();
  const { data, error, loading, reload, setData } = useGet<Insight[]>("/insights");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");

  const items = useMemo(() => {
    let list = data ?? [];
    if (kinds) list = list.filter((i) => kinds.includes(i.kind));
    if (filter !== "all") list = list.filter((i) => i.recommendation === filter);
    return list;
  }, [data, kinds, filter]);

  const monthly = items.filter((i) => i.confidence >= 0.5).reduce((t, i) => t + i.monthly_savings, 0);

  async function refresh() {
    setBusy(true);
    setActionError(null);
    try {
      setData(await post<Insight[]>("/insights/refresh"));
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
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not dismiss");
    }
  }

  return (
    <div className="fade-up">
      <PageHeader
        title={title}
        subtitle={subtitle}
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
              {[["all", "All"], ["cancel", "Cancel"], ["downgrade", "Downgrade"], ["pause", "Pause"], ["review", "Review"]].map(([k, l]) => (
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
              <EmptyState icon={<BrainCircuit size={26} />} title="Nothing to flag" body={emptyBody} />
            ) : (
              items.map((i) => <InsightCard key={i.id} insight={i} onDismiss={dismiss} />)
            )}
          </div>

          <div className="space-y-6">
            <Card holo>
              <p className="text-sm text-gray-400">Evidence-backed savings</p>
              <p className="mt-2 text-3xl font-bold text-emerald-400">{fmt(monthly * 12)}<span className="text-base font-normal text-gray-500"> /yr</span></p>
              <p className="mt-2 text-xs leading-5 text-gray-500">Only counts insights with at least 50% confidence. Estimates, not guarantees.</p>
            </Card>
            <Card>
              <h3 className="mb-3 font-semibold">How these are produced</h3>
              <ul className="space-y-2.5 text-xs leading-5 text-gray-400">
                <li><span className="text-gray-200">Rule-based:</span> unused/low-value (needs usage you log), price increases, overlaps, budget checks.</li>
                <li><span className="text-gray-200">Isolation Forest:</span> unsupervised anomaly detection fitted on your own transactions — needs 40+.</li>
                <li><span className="text-gray-200">Linear regression:</span> subscription spend trend — needs 4+ full months.</li>
                <li>No model is pre-trained and nothing is guessed when data is missing. Each card tells you its method and confidence.</li>
              </ul>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
