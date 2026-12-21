"use client";

import Link from "next/link";
import { ArrowUpRight, Activity, CalendarDays, Clock, Coins, Sparkles, Target, Upload, Wallet, Zap } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useGet } from "@/lib/use-api";
import { daysLabel, fmtDate, useMoney } from "@/lib/format";
import type { Dashboard, Goal } from "@/lib/types";
import { Avatar, Badge, Card, EmptyState, ErrorBox, ProgressBar, SectionTitle, Skeleton } from "@/components/ui";
import { CategoryDonut, TrendChart } from "@/components/charts";
import { InsightCard } from "@/components/insight-card";

function Stat({ title, value, sub, icon: Icon, accent }: { title: string; value: string; sub: string; icon: typeof Wallet; accent: string }) {
  return (
    <Card className="group hover:-translate-y-1 hover:shadow-[0_10px_35px_rgba(139,92,246,0.08)]">
      <div className={`mb-4 inline-flex rounded-xl p-3 ${accent}`}>
        <Icon size={20} />
      </div>
      <p className="text-sm text-gray-400">{title}</p>
      <p className="mt-1.5 text-3xl font-bold tracking-tight text-white">{value}</p>
      <p className="mt-1.5 text-sm text-gray-500">{sub}</p>
    </Card>
  );
}

export default function OverviewPage() {
  const { user } = useAuth();
  const { fmt } = useMoney();
  const { data: d, error, loading, reload } = useGet<Dashboard>("/dashboard");
  const { data: goals } = useGet<Goal[]>("/goals");

  const first = user?.name.split(" ")[0];

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (loading || !d) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-16 w-80" />
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-40" />
          ))}
        </div>
        <Skeleton className="h-72" />
      </div>
    );
  }

  const topInsight = d.insights.find((i) => i.monthly_savings > 0) ?? d.insights[0];
  const goal = goals?.find((g) => !g.is_complete);

  return (
    <div className="fade-up space-y-7">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <span className="mb-3 inline-flex items-center rounded-full border border-violet-400/20 bg-violet-500/10 px-3 py-1.5 text-xs font-medium tracking-wide text-violet-300">
            <Sparkles size={13} className="mr-1.5" /> SMART MONEY
          </span>
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">
            Welcome back{first ? `, ${first}` : ""}.{" "}
            <span className="bg-gradient-to-r from-violet-300 to-indigo-300 bg-clip-text text-transparent">Your money, under control.</span>
          </h1>
        </div>
        <Link
          href="/import"
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/[0.09] px-4 py-3 text-sm font-medium text-gray-200 transition hover:border-violet-400/30 hover:bg-white/[0.04]"
        >
          <Upload size={16} /> Import transactions
        </Link>
      </div>

      {!d.has_data ? (
        <EmptyState
          icon={<Wallet size={26} />}
          title="No subscriptions yet"
          body="Upload a bank statement CSV and Worthly will detect your recurring payments automatically — or add subscriptions by hand."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <Link href="/import" className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white">
                Import a CSV
              </Link>
              <Link href="/subscriptions" className="rounded-xl border border-white/[0.09] px-5 py-3 text-sm text-gray-300 hover:bg-white/[0.04]">
                Add manually
              </Link>
            </div>
          }
        />
      ) : (
        <>
          <section className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
            <Stat title="Monthly subscription spend" value={fmt(d.monthly_spend)} sub={`Across ${d.active_count} active subscription${d.active_count === 1 ? "" : "s"}`} icon={Wallet} accent="bg-violet-500/15 text-violet-300" />
            <Stat title="Annualised spend" value={fmt(d.annual_spend)} sub="If nothing changes" icon={Coins} accent="bg-indigo-500/15 text-indigo-300" />
            <Stat
              title="Potential savings / year"
              value={fmt(d.potential_annual_savings)}
              sub={d.potential_annual_savings > 0 ? `${fmt(d.potential_monthly_savings)}/mo from evidence-backed insights` : "No evidence-backed savings found yet"}
              icon={Zap}
              accent="bg-emerald-500/15 text-emerald-300"
            />
            <Stat
              title="Renewals this week"
              value={String(d.renewals_within_reminder_window)}
              sub={`${d.paused_count} paused · ${d.cancelled_count} cancelled`}
              icon={CalendarDays}
              accent="bg-sky-500/15 text-sky-300"
            />
          </section>

          {d.detected_needing_review > 0 && (
            <Link href="/subscriptions" className="flex items-center gap-3 rounded-xl border border-violet-400/20 bg-violet-500/[0.07] p-4 text-sm text-violet-200 transition hover:bg-violet-500/10">
              <Sparkles size={17} />
              <span className="flex-1">
                {d.detected_needing_review} detected subscription{d.detected_needing_review === 1 ? "" : "s"} need your review — confirm or remove them.
              </span>
              <ArrowUpRight size={16} />
            </Link>
          )}

          <section className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <SectionTitle title="Spending trend" subtitle="Charges matched to your subscriptions, by month" />
              {d.spending_trend.length > 1 ? (
                <TrendChart data={d.spending_trend} />
              ) : (
                <p className="py-16 text-center text-sm text-gray-500">Import a few months of transactions to see your trend.</p>
              )}
            </Card>

            <Card holo className="bg-gradient-to-br from-[#1c1930] to-[#131421]">
              <div className="mb-4 flex items-center gap-2 text-violet-300">
                <Sparkles size={16} />
                <span className="text-sm font-semibold">Worthly insight</span>
              </div>
              {topInsight ? (
                <>
                  <h3 className="text-lg font-semibold leading-7">{topInsight.title}</h3>
                  <p className="mt-3 text-sm leading-6 text-gray-400">{topInsight.explanation}</p>
                  {topInsight.monthly_savings > 0 && (
                    <div className="mt-4 rounded-xl border border-white/[0.07] bg-black/20 p-4">
                      <div className="flex items-center justify-between">
                        <span className="text-sm text-gray-400">Potential savings</span>
                        <span className="text-lg font-bold text-emerald-400">{fmt(topInsight.monthly_savings * 12)}/yr</span>
                      </div>
                    </div>
                  )}
                  <Link href="/insights" className="mt-5 block rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 py-3 text-center text-sm font-semibold text-white transition hover:-translate-y-0.5 hover:shadow-lg hover:shadow-violet-500/20">
                    See all insights <ArrowUpRight size={15} className="ml-1 inline" />
                  </Link>
                </>
              ) : (
                <p className="text-sm leading-6 text-gray-400">
                  No insights yet. Record how often you use each subscription on the Usage page, or import more transaction history, and Worthly will start spotting waste.
                </p>
              )}
            </Card>
          </section>

          <section className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <SectionTitle title="Spending by category" subtitle="Monthly cost of active subscriptions" />
              <CategoryDonut data={d.category_breakdown} />
            </Card>

            <Card>
              <SectionTitle title="Upcoming renewals" subtitle="Stay ahead of payments" action={<CalendarDays size={19} className="text-violet-300" />} />
              {d.upcoming_renewals.length === 0 ? (
                <p className="py-6 text-sm text-gray-500">Nothing renews in the next 30 days.</p>
              ) : (
                <ul className="space-y-4">
                  {d.upcoming_renewals.slice(0, 5).map((r) => (
                    <li key={r.subscription_id} className="flex items-center gap-3">
                      <Avatar name={r.name} size={40} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-gray-200">{r.name}</p>
                        <p className={`mt-0.5 text-xs ${r.days_until <= 3 ? "text-orange-400" : "text-gray-500"}`}>
                          {daysLabel(r.days_until)} · {fmtDate(r.renewal_date)}
                        </p>
                      </div>
                      <p className="text-sm font-semibold text-gray-200">{fmt(r.amount)}</p>
                    </li>
                  ))}
                </ul>
              )}
              {d.renewals_within_reminder_window > 0 && (
                <div className="mt-5 flex items-center gap-2 rounded-xl border border-orange-500/15 bg-orange-500/[0.05] p-3 text-sm text-orange-300">
                  <Clock size={15} /> {d.renewals_within_reminder_window} renewing soon — review before you&apos;re charged.
                </div>
              )}
            </Card>
          </section>

          <section className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <SectionTitle
                title="Recently detected"
                subtitle="Found automatically in your imported transactions"
                action={
                  <Link href="/subscriptions" className="text-sm text-violet-300 hover:text-violet-200">
                    View all <ArrowUpRight size={14} className="ml-0.5 inline" />
                  </Link>
                }
              />
              {d.recently_detected.length === 0 ? (
                <p className="py-6 text-sm text-gray-500">Nothing detected yet — import a bank statement to find recurring payments.</p>
              ) : (
                <ul className="grid gap-3 md:grid-cols-2">
                  {d.recently_detected.map((s) => (
                    <li key={s.id} className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-[#171825] p-3.5">
                      <Avatar name={s.name} size={42} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium text-gray-100">{s.name}</p>
                        <p className="mt-0.5 text-xs text-gray-500">
                          {fmt(s.amount)} / {s.billing_cycle} · {Math.round((s.confidence ?? 0) * 100)}% confident
                        </p>
                      </div>
                      {!s.is_confirmed && <Badge tone="violet">Review</Badge>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card holo>
              <SectionTitle title="Savings goal" action={<Target size={19} className="text-violet-300" />} />
              {goal ? (
                <>
                  <p className="text-lg font-semibold">{goal.name}</p>
                  <div className="mt-4 flex items-end justify-between">
                    <span className="text-2xl font-bold">{fmt(goal.current_amount)}</span>
                    <span className="text-sm font-semibold text-violet-300">{Math.round(goal.progress_percent)}%</span>
                  </div>
                  <div className="mt-3">
                    <ProgressBar value={goal.progress_percent} />
                  </div>
                  <p className="mt-2 text-xs text-gray-500">Target {fmt(goal.target_amount)}</p>
                  {goal.subscription_savings_monthly > 0 && (
                    <p className="mt-4 rounded-xl border border-emerald-500/15 bg-emerald-500/[0.05] p-3 text-sm leading-6 text-gray-400">
                      <Activity size={14} className="mr-1.5 inline text-emerald-300" />
                      Redirecting {fmt(goal.subscription_savings_monthly)}/mo of subscription savings
                      {goal.months_sooner ? ` could get you there ${goal.months_sooner} month${goal.months_sooner === 1 ? "" : "s"} sooner.` : " would speed this goal up."}
                    </p>
                  )}
                </>
              ) : (
                <p className="text-sm leading-6 text-gray-500">Create a savings goal for anything you want — a car, a laptop, a trip — and see how subscription savings could speed it up.</p>
              )}
              <Link href="/goals" className="mt-5 block rounded-xl border border-white/[0.09] py-3 text-center text-sm text-gray-300 transition hover:border-violet-400/30 hover:bg-white/[0.04]">
                {goal ? "Manage goals" : "Create a goal"}
              </Link>
            </Card>
          </section>

          {d.insights.length > 1 && (
            <Card>
              <SectionTitle title="Personalised insights" subtitle="Every recommendation explains why" />
              <div className="space-y-3">
                {d.insights.slice(0, 4).map((i) => (
                  <InsightCard key={i.id} insight={i} />
                ))}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
