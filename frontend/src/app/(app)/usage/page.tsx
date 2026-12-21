"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Activity, ArrowDown, ArrowUp, Minus, Plus, Trash2 } from "lucide-react";
import { del, post } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { fmtDate, useMoney } from "@/lib/format";
import type { Subscription, UsageRecord, UsageStat } from "@/lib/types";
import { Avatar, Badge, Button, Card, EmptyState, ErrorBox, Field, Input, PageHeader, SectionTitle, Select, Skeleton } from "@/components/ui";

function verdictTone(s: UsageStat) {
  if (!s.tracked) return "gray" as const;
  if (s.uses_last_30_days === 0) return "rose" as const;
  if (s.uses_last_30_days <= 2) return "orange" as const;
  return "green" as const;
}

export default function UsagePage() {
  const { fmt } = useMoney();
  const stats = useGet<UsageStat[]>("/usage/stats");
  const subs = useGet<Subscription[]>("/subscriptions?status=active");
  const records = useGet<UsageRecord[]>("/usage?days=30");
  const [subId, setSubId] = useState("");
  const [date, setDate] = useState("");
  const [qty, setQty] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const nameOf = (id: number) => subs.data?.find((s) => s.id === id)?.name ?? `#${id}`;
  const selected = subId || (subs.data?.[0] ? String(subs.data[0].id) : "");
  // Local "today" (YYYY-MM-DD), computed once on the client; this page only renders after the auth gate.
  const [todayIso, setTodayIso] = useState("");
  useEffect(() => {
    const d = new Date();
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTodayIso(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`);
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await post("/usage", { subscription_id: Number(selected), used_on: date || todayIso || undefined, quantity: Number(qty) || 1 });
      await Promise.all([stats.reload(), records.reload()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    try {
      await del(`/usage/${id}`);
      await Promise.all([stats.reload(), records.reload()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete");
    }
  }

  const trend = (t: UsageStat["trend"]) =>
    t === "up" ? <ArrowUp size={14} className="text-emerald-400" /> : t === "down" ? <ArrowDown size={14} className="text-orange-400" /> : <Minus size={14} className="text-gray-500" />;

  return (
    <div className="fade-up">
      <PageHeader
        title="Usage tracking"
        subtitle="Log when you actually use a subscription. Worthly turns that into cost-per-use and flags the ones that aren't earning their keep."
      />
      {(stats.error || subs.error) && <ErrorBox message={(stats.error || subs.error)!} onRetry={stats.reload} />}

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {stats.loading && !stats.data ? (
            <Skeleton className="h-64" />
          ) : stats.data && stats.data.length === 0 ? (
            <EmptyState icon={<Activity size={26} />} title="No active subscriptions to track" body="Add or import subscriptions first, then log your usage here." />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {stats.data?.map((s) => (
                <Card key={s.subscription_id} className="!p-5">
                  <div className="flex items-center gap-3">
                    <Avatar name={s.name} size={40} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-gray-100">{s.name}</p>
                      <p className="text-xs text-gray-500">{fmt(s.monthly_cost)}/month</p>
                    </div>
                    <Badge tone={verdictTone(s)}>{s.tracked ? (s.uses_last_30_days === 0 ? "Unused" : s.uses_last_30_days <= 2 ? "Low value" : "Used") : "No data"}</Badge>
                  </div>
                  <div className="mt-5 grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-xl bg-black/20 p-3">
                      <p className="text-xl font-bold">{s.uses_last_30_days}</p>
                      <p className="mt-0.5 text-[11px] text-gray-500">uses · 30 days</p>
                    </div>
                    <div className="rounded-xl bg-black/20 p-3">
                      <p className="text-xl font-bold">{s.cost_per_use != null ? fmt(s.cost_per_use, { compact: true }) : "—"}</p>
                      <p className="mt-0.5 text-[11px] text-gray-500">cost / use</p>
                    </div>
                    <div className="rounded-xl bg-black/20 p-3">
                      <p className="flex items-center justify-center gap-1 text-xl font-bold">
                        {s.uses_previous_30_days} {trend(s.trend)}
                      </p>
                      <p className="mt-0.5 text-[11px] text-gray-500">prev. 30 days</p>
                    </div>
                  </div>
                  <p className="mt-3 text-xs text-gray-500">{s.verdict}</p>
                </Card>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-6">
          <Card holo>
            <SectionTitle title="Log usage" />
            {subs.data && subs.data.length === 0 ? (
              <p className="text-sm text-gray-500">No active subscriptions yet.</p>
            ) : (
              <form onSubmit={submit} className="space-y-4">
                {error && <ErrorBox message={error} />}
                <Field label="Subscription">
                  <Select value={selected} onChange={(e) => setSubId(e.target.value)}>
                    {subs.data?.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </Select>
                </Field>
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Date">
                    <Input type="date" value={date} max={todayIso} onChange={(e) => setDate(e.target.value)} />
                  </Field>
                  <Field label="Times used">
                    <Input type="number" min={1} max={1000} value={qty} onChange={(e) => setQty(e.target.value)} />
                  </Field>
                </div>
                <p className="text-xs text-gray-600">Leave the date empty for today.</p>
                <Button type="submit" loading={busy} className="w-full">
                  <Plus size={16} /> Record usage
                </Button>
              </form>
            )}
          </Card>

          <Card>
            <SectionTitle title="Last 30 days" />
            {records.data && records.data.length > 0 ? (
              <ul className="max-h-72 divide-y divide-white/[0.05] overflow-y-auto">
                {records.data.map((r) => (
                  <li key={r.id} className="flex items-center gap-3 py-2.5 text-sm">
                    <span className="flex-1 truncate text-gray-300">{nameOf(r.subscription_id)}</span>
                    <span className="text-gray-500">
                      {r.quantity}× · {fmtDate(r.used_on)}
                    </span>
                    <button onClick={() => remove(r.id)} aria-label="Delete usage record" className="rounded-lg p-1.5 text-gray-600 hover:bg-white/[0.06] hover:text-rose-300">
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-gray-500">Nothing logged yet.</p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}


