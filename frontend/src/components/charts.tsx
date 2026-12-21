"use client";

import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useMoney } from "@/lib/format";

export const CHART_COLORS = ["#8b5cf6", "#38bdf8", "#34d399", "#f59e0b", "#f472b6", "#6366f1", "#2dd4bf", "#fb7185", "#a78bfa", "#94a3b8"];

const tip = {
  contentStyle: { background: "#0f1019", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, color: "#fff", fontSize: 12 },
  itemStyle: { color: "#c4b5fd" },
  labelStyle: { color: "#9ca3af" },
};

function monthLabel(ym: string) {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-GB", { month: "short" });
}

export function TrendChart({ data }: { data: { month: string; amount: number }[] }) {
  const { fmt } = useMoney();
  const rows = data.map((d) => ({ ...d, label: monthLabel(d.month) }));
  return (
    <div className="h-[230px] w-full" role="img" aria-label="Monthly subscription spending trend">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8b5cf6" stopOpacity={0.45} />
              <stop offset="100%" stopColor="#8b5cf6" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "#6b7280", fontSize: 12 }} />
          <YAxis tickLine={false} axisLine={false} width={52} tick={{ fill: "#6b7280", fontSize: 12 }} tickFormatter={(v) => fmt(v, { compact: true })} />
          <Tooltip {...tip} formatter={(v) => [fmt(Number(v)), "Spent"]} />
          <Area type="monotone" dataKey="amount" stroke="#a78bfa" strokeWidth={2.2} fill="url(#trendFill)" />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CategoryDonut({ data }: { data: { category: string; monthly_amount: number; percent: number }[] }) {
  const { fmt } = useMoney();
  const total = data.reduce((s, d) => s + d.monthly_amount, 0);
  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row">
      <div className="relative h-[170px] w-[170px] shrink-0" role="img" aria-label="Spending by category">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey="monthly_amount" nameKey="category" innerRadius={55} outerRadius={80} paddingAngle={2} stroke="none">
              {data.map((_, i) => (
                <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip {...tip} formatter={(v) => fmt(Number(v)) + "/mo"} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-bold">{fmt(total, { compact: true })}</span>
          <span className="text-[11px] text-gray-500">per month</span>
        </div>
      </div>
      <ul className="w-full flex-1 space-y-2.5">
        {data.map((d, i) => (
          <li key={d.category} className="flex items-center gap-3 text-sm">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} />
            <span className="flex-1 truncate text-gray-300">{d.category}</span>
            <span className="text-gray-400">{fmt(d.monthly_amount)}</span>
            <span className="w-10 text-right text-xs text-gray-500">{d.percent.toFixed(0)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function UsageSpark({ values }: { values: number[] }) {
  const max = Math.max(1, ...values);
  return (
    <div className="flex h-8 items-end gap-1" aria-hidden>
      {values.map((v, i) => (
        <div key={i} className="w-2 rounded-sm bg-violet-400/70" style={{ height: `${Math.max(8, (v / max) * 100)}%` }} />
      ))}
    </div>
  );
}
