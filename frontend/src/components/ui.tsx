"use client";

import { useEffect, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { AlertTriangle, Loader2, X } from "lucide-react";
import { colorFor } from "@/lib/format";

export function Card({ children, className = "", holo = false }: { children: ReactNode; className?: string; holo?: boolean }) {
  return (
    <div className={`glass rounded-2xl p-5 sm:p-6 transition-colors duration-300 hover:border-violet-400/20 ${holo ? "holo" : ""} ${className}`}>
      {children}
    </div>
  );
}

export function SectionTitle({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="mb-5 flex items-start justify-between gap-3">
      <div>
        <h3 className="text-lg font-semibold text-white">{title}</h3>
        {subtitle && <p className="mt-1 text-sm text-gray-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "danger" | "outline";
  loading?: boolean;
  size?: "sm" | "md";
};
export function Button({ variant = "primary", loading, size = "md", className = "", children, disabled, ...rest }: BtnProps) {
  const styles = {
    primary: "bg-gradient-to-r from-violet-600 to-indigo-600 text-white hover:-translate-y-0.5 hover:shadow-lg hover:shadow-violet-500/20",
    outline: "border border-white/[0.09] text-gray-300 hover:border-violet-400/30 hover:bg-white/[0.04] hover:text-white",
    ghost: "text-gray-400 hover:bg-white/[0.05] hover:text-white",
    danger: "border border-rose-500/25 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20",
  }[variant];
  const pad = size === "sm" ? "px-3 py-2 text-xs" : "px-4 py-3 text-sm";
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:translate-y-0 ${pad} ${styles} ${className}`}
    >
      {loading && <Loader2 size={15} className="animate-spin" />}
      {children}
    </button>
  );
}

const fieldCls =
  "mt-2 w-full rounded-xl border border-white/[0.09] bg-[#0d0e18] px-4 py-3 text-sm text-white outline-none transition placeholder:text-gray-600 focus:border-violet-400/50 focus:ring-2 focus:ring-violet-500/10";

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-sm text-gray-400">
      {label}
      {children}
      {hint && <span className="mt-1.5 block text-xs text-gray-600">{hint}</span>}
    </label>
  );
}
export const Input = ({ className = "", ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={`${fieldCls} ${className}`} />;
export const Select = ({ className = "", ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={`${fieldCls} ${className}`} />;

export function Badge({ children, tone = "gray" }: { children: ReactNode; tone?: "gray" | "green" | "orange" | "violet" | "rose" | "sky" }) {
  const t = {
    gray: "bg-white/[0.06] text-gray-400",
    green: "bg-emerald-500/10 text-emerald-400",
    orange: "bg-orange-500/10 text-orange-400",
    violet: "bg-violet-500/15 text-violet-300",
    rose: "bg-rose-500/10 text-rose-300",
    sky: "bg-sky-500/10 text-sky-300",
  }[tone];
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ${t}`}>{children}</span>;
}

export function Avatar({ name, size = 44 }: { name: string; size?: number }) {
  const c = colorFor(name);
  return (
    <div
      className="flex shrink-0 items-center justify-center rounded-xl font-bold"
      style={{ width: size, height: size, backgroundColor: `${c}22`, color: c, fontSize: size * 0.42 }}
    >
      {name.trim().charAt(0).toUpperCase() || "?"}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} />;
}

export function EmptyState({ icon, title, body, action }: { icon: ReactNode; title: string; body: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-white/[0.1] px-6 py-12 text-center">
      <div className="mb-4 rounded-2xl bg-violet-500/10 p-4 text-violet-300">{icon}</div>
      <h4 className="text-base font-semibold text-white">{title}</h4>
      <p className="mt-2 max-w-md text-sm leading-6 text-gray-500">{body}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-rose-500/20 bg-rose-500/[0.07] p-4 text-sm text-rose-200">
      <AlertTriangle size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">{message}</div>
      {onRetry && (
        <button onClick={onRetry} className="text-xs font-semibold underline underline-offset-2">
          Retry
        </button>
      )}
    </div>
  );
}

export function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-sm sm:items-center sm:p-6" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}
        className="fade-up glass max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-2xl bg-[#11121d] p-6 sm:rounded-2xl"
      >
        <div className="mb-5 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-white">{title}</h3>
          <button onClick={onClose} aria-label="Close" className="rounded-lg p-2 text-gray-500 hover:bg-white/[0.06] hover:text-white">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ProgressBar({ value, tone = "violet" }: { value: number; tone?: "violet" | "green" | "orange" }) {
  const bar = { violet: "from-violet-500 to-indigo-400", green: "from-emerald-500 to-emerald-300", orange: "from-orange-500 to-amber-300" }[tone];
  return (
    <div className="h-2.5 overflow-hidden rounded-full bg-white/[0.07]" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`h-full rounded-full bg-gradient-to-r ${bar} transition-all duration-700`} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-sm text-gray-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
