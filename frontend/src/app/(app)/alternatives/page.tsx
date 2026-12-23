"use client";

import Link from "next/link";
import { useState } from "react";
import { Calculator, GitCompareArrows, Info } from "lucide-react";
import { useGet } from "@/lib/use-api";
import { CYCLE_LABEL, fmtDate, useMoney } from "@/lib/format";
import type { AltItem, AltOption, Alternatives } from "@/lib/types";
import { Avatar, Badge, Card, EmptyState, ErrorBox, Input, PageHeader, Skeleton } from "@/components/ui";

const LEVEL: Record<string, { label: string; tone: "rose" | "orange" | "green" | "gray" | "sky" }> = {
  unused: { label: "Unused (30 days)", tone: "rose" },
  low: { label: "Low use", tone: "orange" },
  moderate: { label: "Moderate use", tone: "sky" },
  high: { label: "Heavily used", tone: "green" },
  unknown: { label: "Usage not tracked", tone: "gray" },
};

const PRICING: Record<AltOption["pricing"], { label: string; tone: "green" | "orange" | "gray"; hint: string }> = {
  your_data: { label: "From your data", tone: "green", hint: "Arithmetic on what you actually pay." },
  estimate: { label: "Estimate", tone: "orange", hint: "Rests on an assumption, not a real price." },
  generic: { label: "General guidance", tone: "gray", hint: "No price available. Plans vary by provider and country." },
};

const PER_MONTH: Record<string, number> = { weekly: 52 / 12, monthly: 1, quarterly: 1 / 3, yearly: 1 / 12 };

function PlanCalculator({ item }: { item: AltItem }) {
  const { fmt } = useMoney();
  const [price, setPrice] = useState("");
  const n = Number(price);
  const valid = price !== "" && n >= 0;
  const monthlySaving = valid ? (item.amount - n) * PER_MONTH[item.billing_cycle] : 0;
  return (
    <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/20 p-3">
      <label className="flex items-center gap-2 text-xs text-gray-400">
        <Calculator size={14} className="text-violet-300" />
        Found a cheaper plan? Enter its price per {CYCLE_LABEL[item.billing_cycle]} to see the real difference:
      </label>
      <Input type="number" min="0" step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} placeholder={`Currently ${fmt(item.amount)}`} aria-label={`Price of a cheaper ${item.name} plan`} className="!mt-2 !py-2" />
      {valid && (
        <p className={`mt-2 text-sm ${monthlySaving > 0 ? "text-emerald-400" : "text-gray-400"}`}>
          {monthlySaving > 0 ? `Saves ${fmt(monthlySaving)}/month (${fmt(monthlySaving * 12)}/year)` : "That isn't cheaper than what you pay now."}{" "}
          <span className="text-xs text-gray-500">(your figure)</span>
        </p>
      )}
    </div>
  );
}

function ItemCard({ item }: { item: AltItem }) {
  const { fmt } = useMoney();
  const lvl = LEVEL[item.usage.level];
  const u = item.usage;
  return (
    <Card>
      <div className="flex flex-wrap items-start gap-3">
        <Avatar name={item.name} />
        <div className="min-w-0 flex-1">
          <h3 className="text-lg font-semibold">{item.name}</h3>
          <p className="mt-0.5 text-sm text-gray-500">
            {item.category} · {fmt(item.amount)} / {CYCLE_LABEL[item.billing_cycle]}
            {item.next_renewal && ` · renews ${fmtDate(item.next_renewal)}`}
          </p>
        </div>
        <Badge tone={lvl.tone}>{lvl.label}</Badge>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-black/20 p-3">
          <p className="text-lg font-bold">{fmt(item.monthly_cost)}</p>
          <p className="text-[11px] text-gray-500">per month</p>
        </div>
        <div className="rounded-xl bg-black/20 p-3">
          <p className="text-lg font-bold">{fmt(item.annual_cost)}</p>
          <p className="text-[11px] text-gray-500">per year</p>
        </div>
        <div className="rounded-xl bg-black/20 p-3">
          <p className="text-lg font-bold">{u.tracked ? u.usage_days_last_30 : "—"}</p>
          <p className="text-[11px] text-gray-500">{u.tracked ? "days used · 30 days" : "no usage logged"}</p>
        </div>
        <div className="rounded-xl bg-black/20 p-3">
          <p className="text-lg font-bold">
            {u.cost_per_hour != null ? fmt(u.cost_per_hour) : u.cost_per_usage_day != null ? fmt(u.cost_per_usage_day) : "—"}
          </p>
          <p className="text-[11px] text-gray-500">{u.cost_per_hour != null ? "per hour used" : "per day used"}</p>
        </div>
      </div>
      {!u.tracked && (
        <p className="mt-3 text-xs text-gray-500">
          Worthly can&apos;t judge value without usage. <Link href="/usage" className="text-violet-300 hover:text-violet-200">Log your usage</Link> for sharper advice.
        </p>
      )}

      <div className="mt-5">
        <h4 className="mb-2 text-sm font-semibold text-gray-200">Why review this?</h4>
        <ul className="space-y-1.5 text-sm text-gray-400">
          {item.reasons.map((r) => (
            <li key={r} className="flex gap-2"><span className="text-violet-400">•</span>{r}</li>
          ))}
        </ul>
      </div>

      <div className="mt-5 space-y-3">
        <h4 className="text-sm font-semibold text-gray-200">Options</h4>
        {item.options.map((o, idx) => {
          const p = PRICING[o.pricing];
          return (
            <div key={idx} className="rounded-xl border border-white/[0.07] bg-[#171825] p-4">
              <div className="flex flex-wrap items-center gap-2">
                <p className="font-medium text-gray-100">{o.title}</p>
                <span title={p.hint}><Badge tone={p.tone}>{p.label}</Badge></span>
                {o.monthly_savings != null && (
                  <span className={`ml-auto text-sm font-semibold ${o.pricing === "your_data" ? "text-emerald-400" : "text-amber-300"}`}>
                    {o.pricing === "estimate" ? "~" : ""}{fmt(o.monthly_savings)}/mo
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-sm leading-6 text-gray-400">{o.description}</p>
              {o.note && <p className="mt-1.5 flex gap-1.5 text-xs leading-5 text-gray-500"><Info size={13} className="mt-0.5 shrink-0" />{o.note}</p>}
              {(o.kind === "cheaper_plan" || o.kind === "compare") && <PlanCalculator item={item} />}
            </div>
          );
        })}
      </div>

      {(item.counted_verified_monthly > 0 || item.counted_estimated_monthly > 0) && (
        <p className="mt-4 text-xs text-gray-500">
          Counts toward your totals as{" "}
          {item.counted_verified_monthly > 0 ? <span className="text-emerald-400">{fmt(item.counted_verified_monthly)}/mo verified</span> : <span className="text-amber-300">~{fmt(item.counted_estimated_monthly)}/mo estimated</span>}
          {" "}- once, however many options are shown.
        </p>
      )}
    </Card>
  );
}

export default function AlternativesPage() {
  const { fmt } = useMoney();
  const { data, error, loading, reload } = useGet<Alternatives>("/alternatives");

  return (
    <div className="fade-up">
      <PageHeader
        title="Smarter alternatives"
        subtitle="Only subscriptions with a data-based reason to review appear here, with options, what they could save, and how reliable each number is."
      />
      {error && <ErrorBox message={error} onRetry={reload} />}

      {loading && !data ? (
        <Skeleton className="h-80" />
      ) : data ? (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2">
            <Card holo>
              <p className="text-sm text-gray-400">Verified savings</p>
              <p className="mt-1.5 text-3xl font-bold text-emerald-400">{fmt(data.summary.verified_annual)}<span className="text-base font-normal text-gray-500"> /yr</span></p>
              <p className="mt-1 text-xs text-gray-500">From your own charges, e.g. cancelling an unused subscription. Same figure as your dashboard.</p>
            </Card>
            <Card>
              <p className="text-sm text-gray-400">Additional estimate</p>
              <p className="mt-1.5 text-3xl font-bold text-amber-300">~{fmt(data.summary.estimated_annual)}<span className="text-base font-normal text-gray-500"> /yr</span></p>
              <p className="mt-1 text-xs text-gray-500">Assumption-based (e.g. a plan half the price). Not included in the verified figure.</p>
            </Card>
          </div>
          <div className="mb-6 flex gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4 text-xs leading-5 text-gray-400">
            <Info size={16} className="mt-0.5 shrink-0 text-violet-300" />
            <p>{data.pricing_note}</p>
          </div>

          {data.items.length === 0 ? (
            data.active_subscriptions === 0 ? (
              <EmptyState
                icon={<GitCompareArrows size={26} />}
                title="No subscriptions to review"
                body="Import a bank statement or add subscriptions, and Worthly will point out the ones worth a second look."
                action={<Link href="/import" className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white">Import a CSV</Link>}
              />
            ) : (
              <EmptyState
                icon={<GitCompareArrows size={26} />}
                title="Nothing worth switching right now"
                body={`None of your ${data.active_subscriptions} subscriptions is unused, barely used, overlapping, much costlier than the rest or recently increased in price. Logging usage on the Usage page lets Worthly judge more of them.`}
                action={<Link href="/usage" className="rounded-xl border border-white/[0.09] px-5 py-3 text-sm text-gray-300 hover:bg-white/[0.04]">Log usage</Link>}
              />
            )
          ) : (
            <div className="space-y-5">
              {data.items.map((it) => (
                <ItemCard key={it.subscription_id} item={it} />
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
