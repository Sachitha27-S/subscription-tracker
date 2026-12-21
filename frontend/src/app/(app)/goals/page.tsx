"use client";

import { useState, type FormEvent } from "react";
import { Pencil, PiggyBank, Plus, Target, Trash2, Zap } from "lucide-react";
import { del, patch, post } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { fmtDate, useMoney } from "@/lib/format";
import type { Goal } from "@/lib/types";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, ProgressBar, Skeleton } from "@/components/ui";

function GoalForm({ initial, onDone, onClose }: { initial: Goal | null; onDone: () => void; onClose: () => void }) {
  const [name, setName] = useState(initial?.name ?? "");
  const [target, setTarget] = useState(initial ? String(initial.target_amount) : "");
  const [saved, setSaved] = useState(initial ? String(initial.current_amount) : "0");
  const [date, setDate] = useState(initial?.target_date ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { name: name.trim(), target_amount: Number(target).toFixed(2), current_amount: Number(saved || 0).toFixed(2) };
      if (initial) await patch(`/goals/${initial.id}`, { ...body, target_date: date || null, clear_target_date: !date });
      else await post("/goals", { ...body, target_date: date || null });
      onDone();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {error && <ErrorBox message={error} />}
      <Field label="What are you saving for?">
        <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} placeholder="e.g. Laptop, Trip to Japan, Emergency fund" autoFocus />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Target amount">
          <Input type="number" min="1" step="0.01" value={target} onChange={(e) => setTarget(e.target.value)} required />
        </Field>
        <Field label="Saved so far">
          <Input type="number" min="0" step="0.01" value={saved} onChange={(e) => setSaved(e.target.value)} />
        </Field>
      </div>
      <Field label="Target date" hint="Optional — set one to get a suggested monthly saving.">
        <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <div className="flex gap-3 pt-2">
        <Button type="submit" loading={busy} className="flex-1">
          {initial ? "Save goal" : "Create goal"}
        </Button>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export default function GoalsPage() {
  const { fmt } = useMoney();
  const { data, error, loading, reload } = useGet<Goal[]>("/goals");
  const [editing, setEditing] = useState<Goal | null>(null);
  const [open, setOpen] = useState(false);
  const [addId, setAddId] = useState<number | null>(null);
  const [addAmt, setAddAmt] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  async function contribute(id: number) {
    const n = Number(addAmt);
    if (!(n > 0)) return;
    try {
      await post(`/goals/${id}/contribute`, { amount: n.toFixed(2) });
      setAddId(null);
      setAddAmt("");
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not add");
    }
  }

  async function remove(g: Goal) {
    if (!window.confirm(`Delete the goal "${g.name}"?`)) return;
    try {
      await del(`/goals/${g.id}`);
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not delete");
    }
  }

  return (
    <div className="fade-up">
      <PageHeader
        title="Savings goals"
        subtitle="Save for anything. Worthly shows how much each goal needs per month — and how redirecting subscription savings could get you there sooner."
        action={
          <Button
            onClick={() => {
              setEditing(null);
              setOpen(true);
            }}
          >
            <Plus size={16} /> New goal
          </Button>
        }
      />
      {error && <ErrorBox message={error} onRetry={reload} />}
      {actionError && <ErrorBox message={actionError} />}

      {loading && !data ? (
        <div className="grid gap-5 md:grid-cols-2">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      ) : data && data.length === 0 ? (
        <EmptyState
          icon={<Target size={26} />}
          title="No goals yet"
          body="A car, a laptop, a holiday, an emergency fund — create whatever matters to you."
          action={<Button onClick={() => setOpen(true)}><Plus size={16} /> Create your first goal</Button>}
        />
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          {data?.map((g) => (
            <Card key={g.id} holo={g.is_complete}>
              <div className="flex items-start gap-3">
                <div className="rounded-xl bg-violet-500/10 p-3 text-violet-300">
                  <PiggyBank size={22} />
                </div>
                <div className="min-w-0 flex-1">
                  <h3 className="truncate text-lg font-semibold">{g.name}</h3>
                  <p className="mt-1 text-sm text-gray-500">{g.target_date ? `Target ${fmtDate(g.target_date, { day: "numeric", month: "short", year: "numeric" })}` : "No target date"}</p>
                </div>
                {g.is_complete && <Badge tone="green">Reached</Badge>}
                <button onClick={() => { setEditing(g); setOpen(true); }} aria-label={`Edit ${g.name}`} className="rounded-lg p-2 text-gray-500 hover:bg-white/[0.06] hover:text-violet-300">
                  <Pencil size={16} />
                </button>
                <button onClick={() => remove(g)} aria-label={`Delete ${g.name}`} className="rounded-lg p-2 text-gray-500 hover:bg-white/[0.06] hover:text-rose-300">
                  <Trash2 size={16} />
                </button>
              </div>

              <div className="mt-6 flex items-end justify-between">
                <div>
                  <p className="text-sm text-gray-500">Saved</p>
                  <p className="mt-1 text-2xl font-bold">{fmt(g.current_amount)}</p>
                </div>
                <p className="text-base font-semibold text-violet-300">{Math.round(g.progress_percent)}%</p>
              </div>
              <div className="mt-3">
                <ProgressBar value={g.progress_percent} tone={g.is_complete ? "green" : "violet"} />
              </div>
              <div className="mt-2 flex justify-between text-sm text-gray-500">
                <span>{fmt(g.remaining_amount)} to go</span>
                <span>Target {fmt(g.target_amount)}</span>
              </div>

              {!g.is_complete && (
                <div className="mt-5 space-y-3">
                  {g.suggested_monthly_saving != null && (
                    <div className="rounded-xl bg-black/20 p-4 text-sm">
                      <span className="text-gray-400">Suggested saving: </span>
                      <span className="font-semibold text-white">{fmt(g.suggested_monthly_saving)}/month</span>
                      {g.months_left != null && <span className="text-gray-500"> for {g.months_left} month{g.months_left === 1 ? "" : "s"}</span>}
                    </div>
                  )}
                  {g.subscription_savings_monthly > 0 ? (
                    <div className="rounded-xl border border-emerald-500/15 bg-emerald-500/[0.05] p-4 text-sm leading-6 text-gray-400">
                      <p className="flex items-center gap-2 font-semibold text-emerald-300">
                        <Zap size={15} /> Subscription savings could help
                      </p>
                      <p className="mt-1.5">
                        Your insights point to about {fmt(g.subscription_savings_monthly)}/month in savings.
                        {g.months_sooner ? ` Adding that to your plan could reach this goal ${g.months_sooner} month${g.months_sooner === 1 ? "" : "s"} sooner (about ${g.months_to_goal_with_savings_added} months instead of ${g.months_left}).` : ""}
                        {g.suggested_monthly_saving == null && g.months_to_goal_with_subscription_savings_only
                          ? ` On their own they would fund this goal in about ${g.months_to_goal_with_subscription_savings_only} months.`
                          : ""}
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-gray-600">No evidence-backed subscription savings yet — track usage or import transactions to see how savings could speed this up.</p>
                  )}

                  {addId === g.id ? (
                    <div className="flex gap-2">
                      <Input type="number" min="0.01" step="0.01" value={addAmt} onChange={(e) => setAddAmt(e.target.value)} placeholder="Amount to add" className="!mt-0" autoFocus />
                      <Button onClick={() => contribute(g.id)}>Add</Button>
                      <Button variant="ghost" onClick={() => setAddId(null)}>Cancel</Button>
                    </div>
                  ) : (
                    <Button variant="outline" className="w-full" onClick={() => { setAddId(g.id); setAddAmt(""); }}>
                      <Plus size={15} /> Add money
                    </Button>
                  )}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} title={editing ? "Edit goal" : "New savings goal"} onClose={() => setOpen(false)}>
        <GoalForm key={editing?.id ?? "new"} initial={editing} onDone={reload} onClose={() => setOpen(false)} />
      </Modal>
    </div>
  );
}
