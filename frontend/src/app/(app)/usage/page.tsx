"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Activity, CalendarCheck, ChevronLeft, ChevronRight, HelpCircle, Pencil, Trash2 } from "lucide-react";
import { del, patch, post } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { fmtDate, useMoney } from "@/lib/format";
import type { UsagePeriod, UsageRecord, UsageStat } from "@/lib/types";
import { Avatar, Badge, Button, Card, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, SectionTitle, Skeleton } from "@/components/ui";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function parseIso(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}
const toIso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function minutesLabel(min: number) {
  const h = Math.floor(min / 60);
  const m = min % 60;
  return h && m ? `${h}h ${m}m` : h ? `${h}h` : `${m}m`;
}

function Hint({ text }: { text: string }) {
  return (
    <span title={text} className="ml-1 inline-flex cursor-help align-middle text-gray-600 hover:text-gray-400" aria-label={text}>
      <HelpCircle size={13} />
    </span>
  );
}

function Tile({ label, value, sub, hint }: { label: string; value: string; sub?: string; hint: string }) {
  return (
    <div className="rounded-xl bg-black/20 p-4">
      <p className="text-2xl font-bold">{value}</p>
      <p className="mt-1 text-xs text-gray-400">
        {label}
        <Hint text={hint} />
      </p>
      {sub && <p className="mt-0.5 text-[11px] text-gray-600">{sub}</p>}
    </div>
  );
}

function Calendar({ period, today, selected, onPick }: { period: UsagePeriod; today: string; selected: string; onPick: (iso: string) => void }) {
  const byDay = useMemo(() => new Map(period.days.map((d) => [d.date, d])), [period.days]);
  const cells = useMemo(() => {
    const start = parseIso(period.period_start);
    const end = parseIso(period.period_end);
    const out: (string | null)[] = Array((start.getDay() + 6) % 7).fill(null); // Monday-first
    for (let d = new Date(start); d <= end; d.setDate(d.getDate() + 1)) out.push(toIso(d));
    return out;
  }, [period.period_start, period.period_end]);

  return (
    <div>
      <div className="grid grid-cols-7 gap-1.5 text-center text-[11px] text-gray-600">
        {WEEKDAYS.map((w) => (
          <div key={w}>{w}</div>
        ))}
      </div>
      <div className="mt-1.5 grid grid-cols-7 gap-1.5">
        {cells.map((iso, i) => {
          if (!iso) return <div key={`b${i}`} />;
          const use = byDay.get(iso);
          const future = today !== "" && iso > today;
          const day = Number(iso.slice(8));
          const first = day === 1 || i === 0 || cells[i - 1] === null;
          const label = use ? `${use.uses} use${use.uses === 1 ? "" : "s"}${use.minutes ? `, ${minutesLabel(use.minutes)}` : ""}` : future ? "In the future" : "No usage logged. Click to log this day";
          return (
            <button
              key={iso}
              type="button"
              disabled={future}
              onClick={() => onPick(iso)}
              title={`${fmtDate(iso, { weekday: "long", day: "numeric", month: "long" })}: ${label}`}
              aria-label={`${iso}: ${label}`}
              aria-pressed={selected === iso}
              className={`relative aspect-square rounded-lg border text-xs transition ${
                use ? "border-violet-400/40 bg-violet-500/25 font-semibold text-violet-100" : future ? "border-transparent text-gray-700" : "border-white/[0.06] text-gray-400 hover:border-violet-400/30 hover:bg-white/[0.04]"
              } ${selected === iso ? "ring-2 ring-violet-400/60" : ""} ${iso === today ? "outline outline-1 outline-sky-400/60" : ""}`}
            >
              {first && !use ? <span className="absolute left-1 top-0.5 text-[9px] text-gray-600">{fmtDate(iso, { month: "short" })}</span> : null}
              {day}
              {use && use.uses > 1 && <span className="absolute bottom-0.5 right-1 text-[9px] text-violet-200">×{use.uses}</span>}
            </button>
          );
        })}
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-gray-600">
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded bg-violet-500/50 align-middle" />Used</span>
        <span><span className="mr-1 inline-block h-2.5 w-2.5 rounded border border-sky-400/60 align-middle" />Today</span>
        <span>Click a day to log it</span>
      </p>
    </div>
  );
}

function EditModal({ record, metric, onClose, onSaved }: { record: UsageRecord | null; metric: "time" | "days"; onClose: () => void; onSaved: () => void }) {
  return (
    <Modal open={!!record} title="Edit usage" onClose={onClose}>
      {record && <EditForm key={record.id} record={record} metric={metric} onClose={onClose} onSaved={onSaved} />}
    </Modal>
  );
}

function EditForm({ record, metric, onClose, onSaved }: { record: UsageRecord; metric: "time" | "days"; onClose: () => void; onSaved: () => void }) {
  const [date, setDate] = useState(record.used_on);
  const [uses, setUses] = useState(String(record.quantity));
  const [mins, setMins] = useState(record.duration_minutes ? String(record.duration_minutes) : "");
  const [note, setNote] = useState(record.note ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await patch(`/usage/${record.id}`, {
        used_on: date,
        quantity: Number(uses) || 1,
        ...(mins ? { duration_minutes: Number(mins) } : { clear_duration: true }),
        note: note.trim() || null,
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {error && <ErrorBox message={error} />}
      <Field label="Day you used it">
        <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Times used that day">
          <Input type="number" min={1} max={1000} value={uses} onChange={(e) => setUses(e.target.value)} />
        </Field>
        <Field label="Time spent (minutes)" hint={metric === "time" ? "Optional." : "Optional; only if it's useful for this service."}>
          <Input type="number" min={1} max={1440} value={mins} onChange={(e) => setMins(e.target.value)} placeholder="e.g. 90" />
        </Field>
      </div>
      <Field label="Note">
        <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Optional" />
      </Field>
      <div className="flex gap-3 pt-2">
        <Button type="submit" loading={busy} className="flex-1">Save changes</Button>
        <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
      </div>
    </form>
  );
}

export default function UsagePage() {
  const { fmt } = useMoney();
  const stats = useGet<UsageStat[]>("/usage/stats");
  const [chosen, setChosen] = useState<number | null>(null);
  const [offset, setOffset] = useState(0);
  const subId = chosen ?? stats.data?.[0]?.subscription_id ?? null;
  const period = useGet<UsagePeriod>(subId ? `/usage/period/${subId}?offset=${offset}` : null);
  const selectedStat = stats.data?.find((s) => s.subscription_id === subId);

  const [today, setToday] = useState("");
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setToday(toIso(new Date()));
  }, []);

  const [date, setDate] = useState("");
  const [hours, setHours] = useState("");
  const [minutes, setMinutes] = useState("");
  const [uses, setUses] = useState("1");
  const [note, setNote] = useState("");
  const [showTime, setShowTime] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<UsageRecord | null>(null);

  const p = period.data;
  const logDate = date || today;
  const timeRelevant = p?.metric === "time";
  const durationMinutes = (Number(hours) || 0) * 60 + (Number(minutes) || 0);

  const reload = () => Promise.all([stats.reload(), period.reload()]);

  async function save(body: { used_on: string; quantity?: number; duration_minutes?: number; note?: string }) {
    if (!subId) return;
    setBusy(true);
    setError(null);
    try {
      await post("/usage", { subscription_id: subId, ...body });
      setHours("");
      setMinutes("");
      setNote("");
      setUses("1");
      setDate("");
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (durationMinutes > 1440) return setError("Time spent can't be more than 24 hours in a day.");
    save({
      used_on: logDate,
      quantity: Number(uses) || 1,
      ...(durationMinutes > 0 && (timeRelevant || showTime) ? { duration_minutes: durationMinutes } : {}),
      ...(note.trim() ? { note: note.trim() } : {}),
    });
  }

  async function remove(r: UsageRecord) {
    if (!window.confirm(`Delete the usage logged on ${fmtDate(r.used_on, { day: "numeric", month: "short", year: "numeric" })}?`)) return;
    try {
      await del(`/usage/${r.id}`);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete");
    }
  }

  function choose(id: number) {
    setChosen(id);
    setOffset(0);
    setDate("");
    setShowTime(false);
    setError(null);
  }

  const periodLabel = p ? `${fmtDate(p.period_start, { day: "numeric", month: "short", year: "numeric" })} – ${fmtDate(p.period_end, { day: "numeric", month: "short", year: "numeric" })}` : "";

  return (
    <div className="fade-up">
      <PageHeader
        title="Usage tracker"
        subtitle="Record the days you actually used each subscription. Worthly turns that into cost per day used (and per hour, where time matters) so you can see what's worth keeping."
      />

      {(stats.error || period.error) && <div className="mb-4"><ErrorBox message={(stats.error || period.error)!} onRetry={reload} /></div>}

      {stats.loading && !stats.data ? (
        <Skeleton className="h-80" />
      ) : stats.data && stats.data.length === 0 ? (
        <EmptyState
          icon={<Activity size={26} />}
          title="No active subscriptions to track"
          body="Usage is logged against a subscription. Add one, or import a bank statement to have them detected."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <Link href="/subscriptions" className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white">Add a subscription</Link>
              <Link href="/import" className="rounded-xl border border-white/[0.09] px-5 py-3 text-sm text-gray-300 hover:bg-white/[0.04]">Import a CSV</Link>
            </div>
          }
        />
      ) : (
        <>
          <div className="mb-6 flex gap-3 overflow-x-auto pb-2" role="tablist" aria-label="Choose a subscription">
            {stats.data?.map((s) => {
              const on = s.subscription_id === subId;
              return (
                <button
                  key={s.subscription_id}
                  role="tab"
                  aria-selected={on}
                  onClick={() => choose(s.subscription_id)}
                  className={`flex min-w-[210px] items-center gap-3 rounded-xl border p-3 text-left transition ${on ? "border-violet-400/40 bg-violet-500/10" : "border-white/[0.07] bg-white/[0.02] hover:border-violet-400/20"}`}
                >
                  <Avatar name={s.name} size={38} />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-gray-100">{s.name}</p>
                    <p className="text-[11px] text-gray-500">
                      {s.tracked ? `${s.usage_days_last_30} day${s.usage_days_last_30 === 1 ? "" : "s"} used · last 30 days` : "Nothing logged yet"}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="grid gap-6 xl:grid-cols-3">
            <div className="space-y-6 xl:col-span-2">
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="text-lg font-semibold">{selectedStat?.name ?? "…"}</h3>
                    <p className="text-sm text-gray-500">
                      Billing period
                      <Hint text="A billing period runs from one renewal to the day before the next. Usage is compared with what you pay for that period." />
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Button variant="outline" size="sm" aria-label="Previous billing period" onClick={() => setOffset((o) => o - 1)} disabled={offset <= -24}>
                      <ChevronLeft size={15} />
                    </Button>
                    <div className="min-w-[210px] text-center">
                      <p className="text-sm font-medium text-gray-100">{periodLabel || "…"}</p>
                      <p className="text-[11px] text-gray-500">{p ? (p.offset === 0 ? "Current period" : p.offset === -1 ? "Previous period" : `${-p.offset} periods ago`) : ""}</p>
                    </div>
                    <Button variant="outline" size="sm" aria-label="Next billing period" onClick={() => setOffset((o) => Math.min(0, o + 1))} disabled={offset >= 0}>
                      <ChevronRight size={15} />
                    </Button>
                  </div>
                </div>
                {p && !p.anchored_on_renewal && (
                  <p className="mt-3 rounded-lg bg-amber-500/[0.07] p-3 text-xs leading-5 text-amber-200">
                    No renewal date is set for this subscription, so Worthly is showing the calendar month and treating the whole {fmt(p.period_cost)} charge as one month&apos;s cost.{" "}
                    <Link href="/subscriptions" className="underline">Add a renewal date</Link> to line this up with your real billing period.
                  </p>
                )}

                {period.loading && !p ? (
                  <Skeleton className="mt-5 h-72" />
                ) : p ? (
                  <>
                    <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
                      <Tile label="Days used" value={String(p.usage_days)} sub={`${p.total_uses} use${p.total_uses === 1 ? "" : "s"} in total`} hint="Number of different days in this period on which you used the service at least once." />
                      <Tile
                        label="Cost per day used"
                        value={p.cost_per_usage_day != null ? fmt(p.cost_per_usage_day) : "—"}
                        sub={`${fmt(p.period_cost)} this period`}
                        hint="What you pay for this billing period divided by the days you used it. Lower is better."
                      />
                      {p.metric === "time" ? (
                        <>
                          <Tile label="Hours used" value={p.total_hours > 0 ? String(p.total_hours) : "—"} sub={p.total_hours > 0 ? undefined : "No durations logged"} hint="Total time from the records where you entered how long you used it. Optional." />
                          <Tile label="Cost per hour" value={p.cost_per_hour != null ? fmt(p.cost_per_hour) : "—"} hint="Period cost divided by hours used. Only shown once you log some durations." />
                        </>
                      ) : (
                        <div className="col-span-2 flex items-center rounded-xl bg-black/20 p-4 text-xs leading-5 text-gray-500">
                          For {p.category.toLowerCase()} services, duration isn&apos;t a useful measure, so Worthly tracks the days you used it.
                        </div>
                      )}
                    </div>
                    {p.in_progress && (
                      <p className="mt-3 text-xs text-gray-500">This period is still running, so the cost per day used will fall as you use it more.</p>
                    )}
                    {p.usage_days === 0 && (
                      <p className="mt-3 rounded-lg bg-black/20 p-3 text-sm text-gray-400">
                        Nothing logged for this period. If you used {p.name} on a day, click it below. If you didn&apos;t use it at all, that is useful information too: Worthly will flag it as unused.
                      </p>
                    )}

                    <div className="mt-6">
                      <Calendar period={p} today={today} selected={logDate} onPick={(iso) => setDate(iso)} />
                    </div>
                  </>
                ) : null}
              </Card>

              <Card>
                <SectionTitle title="History for this period" subtitle="Every record you've logged. Edit or remove anything that's wrong." />
                {p && p.records.length > 0 ? (
                  <ul className="divide-y divide-white/[0.05]">
                    {p.records.map((r) => (
                      <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 text-sm">
                        <span className="w-28 font-medium text-gray-200">{fmtDate(r.used_on, { weekday: "short", day: "numeric", month: "short" })}</span>
                        <span className="text-gray-400">{r.quantity} use{r.quantity === 1 ? "" : "s"}</span>
                        <span className="text-gray-500">{r.duration_minutes ? minutesLabel(r.duration_minutes) : ""}</span>
                        <span className="min-w-0 flex-1 truncate text-gray-500">{r.note}</span>
                        <button onClick={() => setEditing(r)} aria-label={`Edit usage on ${r.used_on}`} className="rounded-lg p-1.5 text-gray-500 hover:bg-white/[0.06] hover:text-violet-300"><Pencil size={14} /></button>
                        <button onClick={() => remove(r)} aria-label={`Delete usage on ${r.used_on}`} className="rounded-lg p-1.5 text-gray-500 hover:bg-white/[0.06] hover:text-rose-300"><Trash2 size={14} /></button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-gray-500">No usage recorded in this billing period.</p>
                )}
              </Card>
            </div>

            <div className="space-y-6">
              <Card holo>
                <SectionTitle title={`Log ${selectedStat?.name ?? "usage"}`} />
                <Button className="w-full" onClick={() => save({ used_on: today })} loading={busy} disabled={!today || !subId}>
                  <CalendarCheck size={16} /> I used it today
                </Button>
                <p className="mt-2 text-xs text-gray-600">One tap. Logs today as a day you used it.</p>

                <form onSubmit={submit} className="mt-5 space-y-4 border-t border-white/[0.07] pt-5">
                  <p className="text-sm font-medium text-gray-300">Or log a different day</p>
                  {error && <ErrorBox message={error} />}
                  <Field label="Day you used it" hint="The day you actually used the service, not today's date. Pick a day on the calendar or choose one here.">
                    <Input type="date" value={logDate} max={today || undefined} onChange={(e) => setDate(e.target.value)} required />
                  </Field>

                  {timeRelevant || showTime ? (
                    <div>
                      <p className="text-sm text-gray-400">
                        Time spent <span className="text-gray-600">(optional)</span>
                        <Hint text="Useful for watching, listening, gaming or studying: it gives you a cost per hour. Leave empty if you don't know." />
                      </p>
                      <div className="mt-2 grid grid-cols-2 gap-3">
                        <Input type="number" min={0} max={24} value={hours} onChange={(e) => setHours(e.target.value)} placeholder="hours" aria-label="Hours" className="!mt-0" />
                        <Input type="number" min={0} max={59} value={minutes} onChange={(e) => setMinutes(e.target.value)} placeholder="minutes" aria-label="Minutes" className="!mt-0" />
                      </div>
                    </div>
                  ) : (
                    <button type="button" onClick={() => setShowTime(true)} className="text-xs text-violet-300 hover:text-violet-200">
                      + Add time spent (not needed for this kind of service)
                    </button>
                  )}

                  <details className="text-sm">
                    <summary className="cursor-pointer select-none text-gray-400 hover:text-gray-200">More options</summary>
                    <div className="mt-3 space-y-4">
                      <Field label="Times used that day" hint="Only change this if you used it more than once.">
                        <Input type="number" min={1} max={1000} value={uses} onChange={(e) => setUses(e.target.value)} />
                      </Field>
                      <Field label="Note">
                        <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Optional" />
                      </Field>
                    </div>
                  </details>

                  <Button type="submit" variant="outline" loading={busy} className="w-full" disabled={!logDate}>
                    Save usage for {logDate ? fmtDate(logDate) : "…"}
                  </Button>
                </form>
              </Card>

              {selectedStat && (
                <Card>
                  <SectionTitle title="Last 30 days" />
                  <div className="space-y-2 text-sm">
                    <div className="flex justify-between"><span className="text-gray-500">Verdict</span><Badge tone={!selectedStat.tracked ? "gray" : selectedStat.uses_last_30_days === 0 ? "rose" : selectedStat.uses_last_30_days <= 2 ? "orange" : "green"}>{selectedStat.verdict}</Badge></div>
                    <div className="flex justify-between"><span className="text-gray-500">Days used</span><span>{selectedStat.usage_days_last_30}</span></div>
                    {selectedStat.metric === "time" && <div className="flex justify-between"><span className="text-gray-500">Hours</span><span>{selectedStat.hours_last_30_days || "—"}</span></div>}
                    <div className="flex justify-between"><span className="text-gray-500">Monthly cost</span><span>{fmt(selectedStat.monthly_cost)}</span></div>
                    <div className="flex justify-between"><span className="text-gray-500">Cost per day used</span><span>{selectedStat.cost_per_usage_day != null ? fmt(selectedStat.cost_per_usage_day) : "—"}</span></div>
                  </div>
                  <p className="mt-3 text-xs leading-5 text-gray-600">Smart Insights and Alternatives update automatically when you log or change usage.</p>
                </Card>
              )}
            </div>
          </div>
        </>
      )}

      <EditModal record={editing} metric={p?.metric ?? "days"} onClose={() => setEditing(null)} onSaved={reload} />
    </div>
  );
}
