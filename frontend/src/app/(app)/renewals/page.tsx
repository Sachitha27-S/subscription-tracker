"use client";

import { CalendarDays } from "lucide-react";
import { useGet } from "@/lib/use-api";
import { CYCLE_LABEL, daysLabel, fmtDate, useMoney } from "@/lib/format";
import type { Subscription } from "@/lib/types";
import { Avatar, Badge, Card, EmptyState, ErrorBox, PageHeader, Skeleton } from "@/components/ui";

function bucket(days: number) {
  if (days <= 7) return "This week";
  if (days <= 30) return "Within 30 days";
  return "Later";
}

export default function RenewalsPage() {
  const { fmt } = useMoney();
  const { data, error, loading, reload } = useGet<Subscription[]>("/subscriptions?status=active&sort=renewal");

  const dated = (data ?? [])
    .filter((s) => s.upcoming_renewal)
    .map((s) => {
      const [y, m, d] = s.upcoming_renewal!.split("-").map(Number);
      const days = Math.round((new Date(y, m - 1, d).getTime() - new Date(new Date().setHours(0, 0, 0, 0)).getTime()) / 86400000);
      return { s, days };
    });
  const undated = (data ?? []).filter((s) => !s.upcoming_renewal);
  const groups = ["This week", "Within 30 days", "Later"].map((g) => ({ g, items: dated.filter((x) => bucket(x.days) === g) }));
  const weekTotal = groups[0].items.reduce((t, x) => t + x.s.amount, 0);

  return (
    <div className="fade-up">
      <PageHeader title="Renewals" subtitle="Know what's about to be charged — before it happens." />
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data ? (
        <Skeleton className="h-64" />
      ) : data && data.length === 0 ? (
        <EmptyState icon={<CalendarDays size={26} />} title="No active subscriptions" body="Add or import subscriptions to see their renewal dates here." />
      ) : (
        <div className="space-y-6">
          {weekTotal > 0 && (
            <div className="rounded-xl border border-orange-500/15 bg-orange-500/[0.05] p-4 text-sm text-orange-200">
              {fmt(weekTotal)} will be charged in the next 7 days.
            </div>
          )}
          {groups.map(
            ({ g, items }) =>
              items.length > 0 && (
                <Card key={g}>
                  <h3 className="mb-4 text-base font-semibold text-white">{g}</h3>
                  <ul className="divide-y divide-white/[0.05]">
                    {items.map(({ s, days }) => (
                      <li key={s.id} className="flex items-center gap-4 py-3.5">
                        <Avatar name={s.name} size={42} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium text-gray-100">{s.name}</p>
                          <p className="mt-0.5 text-xs text-gray-500">
                            {fmtDate(s.upcoming_renewal, { weekday: "short", day: "numeric", month: "short" })} · billed every {CYCLE_LABEL[s.billing_cycle]}
                          </p>
                        </div>
                        <Badge tone={days <= 3 ? "orange" : "gray"}>{daysLabel(days)}</Badge>
                        <p className="w-24 text-right font-semibold text-gray-100">{fmt(s.amount)}</p>
                      </li>
                    ))}
                  </ul>
                </Card>
              ),
          )}
          {undated.length > 0 && (
            <Card>
              <h3 className="mb-1 text-base font-semibold text-white">No renewal date set</h3>
              <p className="mb-3 text-sm text-gray-500">Edit these on the Subscriptions page to get reminders.</p>
              <div className="flex flex-wrap gap-2">
                {undated.map((s) => (
                  <Badge key={s.id}>{s.name}</Badge>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
