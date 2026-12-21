"use client";

import { useMemo, useState } from "react";
import { Check, Pause, Pencil, Play, Plus, Search, Trash2, TrendingUp, Wallet, XCircle } from "lucide-react";
import { del, patch } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { CATEGORIES, CYCLE_LABEL, fmtDate, useMoney } from "@/lib/format";
import type { Subscription, SubStatus } from "@/lib/types";
import { Avatar, Badge, Button, Card, EmptyState, ErrorBox, Input, PageHeader, Select, Skeleton } from "@/components/ui";
import { SubscriptionFormModal } from "@/components/subscription-form";

const STATUS_TONE = { active: "green", paused: "orange", cancelled: "gray" } as const;

export default function SubscriptionsPage() {
  const { fmt } = useMoney();
  const { data, error, loading, reload } = useGet<Subscription[]>("/subscriptions");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<"all" | SubStatus>("all");
  const [category, setCategory] = useState("all");
  const [cycle, setCycle] = useState("all");
  const [sort, setSort] = useState("name");
  const [editing, setEditing] = useState<Subscription | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const rows = useMemo(() => {
    const list = (data ?? []).filter(
      (s) =>
        (status === "all" || s.status === status) &&
        (category === "all" || s.category === category) &&
        (cycle === "all" || s.billing_cycle === cycle) &&
        s.name.toLowerCase().includes(q.trim().toLowerCase()),
    );
    const by: Record<string, (a: Subscription, b: Subscription) => number> = {
      name: (a, b) => a.name.localeCompare(b.name),
      amount: (a, b) => b.monthly_cost - a.monthly_cost,
      renewal: (a, b) => (a.upcoming_renewal ?? "9999").localeCompare(b.upcoming_renewal ?? "9999"),
    };
    return [...list].sort(by[sort]);
  }, [data, q, status, category, cycle, sort]);

  const active = (data ?? []).filter((s) => s.status === "active");
  const monthly = active.reduce((t, s) => t + s.monthly_cost, 0);
  const categories = useMemo(() => [...new Set([...(data ?? []).map((s) => s.category), ...CATEGORIES])], [data]);

  async function act(id: number, fn: () => Promise<unknown>) {
    setBusyId(id);
    setActionError(null);
    try {
      await fn();
      await reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusyId(null);
    }
  }

  const setStatusOf = (s: Subscription, st: SubStatus) => act(s.id, () => patch(`/subscriptions/${s.id}`, { status: st }));
  const confirm = (s: Subscription) => act(s.id, () => patch(`/subscriptions/${s.id}`, { is_confirmed: true }));
  const remove = (s: Subscription) => {
    if (window.confirm(`Delete "${s.name}"? Its usage records will be deleted too.`)) act(s.id, () => del(`/subscriptions/${s.id}`));
  };

  return (
    <div className="fade-up">
      <PageHeader
        title="Subscriptions"
        subtitle={data ? `${active.length} active · ${fmt(monthly)}/month · ${fmt(monthly * 12)}/year` : "Manage every recurring expense in one place."}
        action={
          <Button
            onClick={() => {
              setEditing(null);
              setFormOpen(true);
            }}
          >
            <Plus size={16} /> Add subscription
          </Button>
        }
      />

      <Card className="mb-6 !p-4">
        <div className="grid gap-3 md:grid-cols-[1fr_auto_auto_auto_auto]">
          <div className="relative">
            <Search size={16} className="pointer-events-none absolute left-4 top-[1.15rem] text-gray-500" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search subscriptions" aria-label="Search subscriptions" className="!mt-0 pl-10" />
          </div>
          <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className="!mt-0">
            <option value="all">All statuses</option>
            <option value="active">Active</option>
            <option value="paused">Paused</option>
            <option value="cancelled">Cancelled</option>
          </Select>
          <Select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} className="!mt-0">
            <option value="all">All categories</option>
            {categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
          <Select aria-label="Billing frequency" value={cycle} onChange={(e) => setCycle(e.target.value)} className="!mt-0">
            <option value="all">Any frequency</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
            <option value="yearly">Yearly</option>
          </Select>
          <Select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)} className="!mt-0">
            <option value="name">Sort: Name</option>
            <option value="amount">Sort: Cost</option>
            <option value="renewal">Sort: Renewal</option>
          </Select>
        </div>
      </Card>

      {actionError && (
        <div className="mb-4">
          <ErrorBox message={actionError} />
        </div>
      )}
      {error && <ErrorBox message={error} onRetry={reload} />}

      {loading && !data ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-52" />
          ))}
        </div>
      ) : data && data.length === 0 ? (
        <EmptyState
          icon={<Wallet size={26} />}
          title="No subscriptions yet"
          body="Add one manually, or import a bank statement on the Import page and Worthly will find them for you."
          action={<Button onClick={() => setFormOpen(true)}><Plus size={16} /> Add your first subscription</Button>}
        />
      ) : rows.length === 0 && data ? (
        <p className="py-16 text-center text-sm text-gray-500">No subscriptions match these filters.</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((s) => (
            <div key={s.id} className={`glass group rounded-2xl p-5 transition-all duration-300 hover:-translate-y-1 hover:border-violet-400/25 ${s.status === "cancelled" ? "opacity-70" : ""}`}>
              <div className="flex items-start gap-3">
                <Avatar name={s.name} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-base font-semibold text-gray-100">{s.name}</p>
                  <p className="mt-1 text-sm text-gray-500">{s.category}</p>
                </div>
                <Badge tone={STATUS_TONE[s.status]}>{s.status}</Badge>
              </div>

              <div className="mt-5">
                <p className="text-2xl font-bold text-white">
                  {fmt(s.amount)}
                  <span className="text-sm font-normal text-gray-500"> / {CYCLE_LABEL[s.billing_cycle]}</span>
                </p>
                <p className="mt-1 text-xs text-gray-500">
                  {fmt(s.monthly_cost)}/mo · {fmt(s.annual_cost)}/yr
                </p>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
                {s.status === "active" && s.upcoming_renewal && (
                  <Badge tone="gray">
                    Renews {fmtDate(s.upcoming_renewal)}
                  </Badge>
                )}
                {s.source === "detected" && <Badge tone="violet">Auto-detected{s.confidence ? ` · ${Math.round(s.confidence * 100)}%` : ""}</Badge>}
                {s.previous_amount != null && s.previous_amount < s.amount && (
                  <Badge tone="rose">
                    <TrendingUp size={12} className="mr-1" /> Price up from {fmt(s.previous_amount)}
                  </Badge>
                )}
              </div>

              {s.source === "detected" && s.detection_reason && (
                <details className="mt-3 text-xs text-gray-500">
                  <summary className="cursor-pointer select-none text-gray-400 hover:text-gray-300">Why was this detected?</summary>
                  <p className="mt-2 leading-5">{s.detection_reason}</p>
                </details>
              )}

              <div className="mt-4 flex items-center gap-1 border-t border-white/[0.06] pt-3">
                {!s.is_confirmed && (
                  <Button size="sm" variant="outline" disabled={busyId === s.id} onClick={() => confirm(s)}>
                    <Check size={14} /> Confirm
                  </Button>
                )}
                <Button size="sm" variant="ghost" aria-label={`Edit ${s.name}`} onClick={() => { setEditing(s); setFormOpen(true); }}>
                  <Pencil size={14} /> Edit
                </Button>
                {s.status === "active" ? (
                  <Button size="sm" variant="ghost" disabled={busyId === s.id} onClick={() => setStatusOf(s, "paused")}>
                    <Pause size={14} /> Pause
                  </Button>
                ) : (
                  <Button size="sm" variant="ghost" disabled={busyId === s.id} onClick={() => setStatusOf(s, "active")}>
                    <Play size={14} /> Resume
                  </Button>
                )}
                {s.status !== "cancelled" && (
                  <Button size="sm" variant="ghost" aria-label={`Mark ${s.name} cancelled`} disabled={busyId === s.id} onClick={() => setStatusOf(s, "cancelled")}>
                    <XCircle size={14} />
                  </Button>
                )}
                <Button size="sm" variant="ghost" aria-label={`Delete ${s.name}`} className="ml-auto hover:!text-rose-300" disabled={busyId === s.id} onClick={() => remove(s)}>
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <SubscriptionFormModal open={formOpen} initial={editing} onClose={() => setFormOpen(false)} onSaved={reload} />
    </div>
  );
}
