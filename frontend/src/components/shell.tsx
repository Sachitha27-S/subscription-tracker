"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  ArrowUpRight,
  BrainCircuit,
  CalendarDays,
  Coins,
  GitCompareArrows,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  Sparkles,
  Target,
  Upload,
  Wallet,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { Skeleton } from "@/components/ui";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/subscriptions", label: "Subscriptions", icon: Wallet },
  { href: "/renewals", label: "Renewals", icon: CalendarDays },
  { href: "/import", label: "Import", icon: Upload },
  { href: "/usage", label: "Usage", icon: Activity },
  { href: "/goals", label: "Savings Goals", icon: Target },
  { href: "/insights", label: "Smart Insights", icon: BrainCircuit },
  { href: "/alternatives", label: "Alternatives", icon: GitCompareArrows },
];

function Brand() {
  return (
    <div className="flex items-center gap-3 px-2">
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-violet-500 to-indigo-600 shadow-lg shadow-violet-600/20">
        <Coins size={23} className="text-white" />
      </div>
      <div>
        <p className="text-2xl font-bold tracking-tight text-white">
          Worthly<span className="text-violet-400">.</span>
        </p>
        <p className="text-[10px] tracking-[0.2em] text-gray-500">SPENDING INTELLIGENCE</p>
      </div>
    </div>
  );
}

function SidebarBody({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const router = useRouter();
  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  return (
    <div className="flex h-full flex-col px-5 py-7">
      <div className="mb-9">
        <Brand />
      </div>
      <p className="mb-3 px-3 text-[11px] font-semibold tracking-[0.18em] text-gray-600">WORKSPACE</p>
      <nav className="space-y-1" aria-label="Main">
        {NAV.map(({ href, label, icon: Icon }) => {
          const sel = isActive(href);
          return (
            <Link
              key={href}
              href={href}
              onClick={onNavigate}
              aria-current={sel ? "page" : undefined}
              className={`group flex w-full items-center gap-3 rounded-xl border px-3 py-3 text-sm transition-all duration-200 ${
                sel
                  ? "border-violet-400/20 bg-gradient-to-r from-violet-500/20 to-indigo-500/10 text-violet-300 shadow-[0_0_18px_rgba(139,92,246,0.08)]"
                  : "border-transparent text-gray-400 hover:translate-x-1 hover:bg-white/[0.04] hover:text-white"
              }`}
            >
              <Icon size={18} className={sel ? "text-violet-300" : "group-hover:text-violet-300"} />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto pt-6">
        <div className="mb-4 rounded-2xl border border-violet-400/15 bg-gradient-to-br from-violet-500/[0.12] to-indigo-500/[0.04] p-4">
          <div className="mb-2 flex items-center gap-2 text-violet-300">
            <Sparkles size={16} />
            <span className="text-sm font-semibold">Worthly Intelligence</span>
          </div>
          <p className="mb-3 text-xs leading-5 text-gray-400">Spot waste, price hikes and savings opportunities.</p>
          <Link
            href="/insights"
            onClick={onNavigate}
            className="block w-full rounded-lg bg-gradient-to-r from-violet-600 to-indigo-600 py-2.5 text-center text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-violet-500/20"
          >
            Explore insights <ArrowUpRight size={14} className="ml-1 inline" />
          </Link>
        </div>

        <Link
          href="/settings"
          onClick={onNavigate}
          className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm transition hover:bg-white/[0.04] hover:text-white ${
            pathname.startsWith("/settings") ? "text-violet-300" : "text-gray-400"
          }`}
        >
          <Settings size={18} /> Settings
        </Link>

        <div className="mt-3 flex items-center gap-3 border-t border-white/[0.07] pt-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 text-sm font-bold text-white">
            {user?.name.charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-gray-200">{user?.name}</p>
            <p className="truncate text-xs text-gray-500">{user?.email}</p>
          </div>
          <button
            onClick={() => {
              logout();
              router.replace("/login");
            }}
            aria-label="Sign out"
            title="Sign out"
            className="rounded-lg p-2 text-gray-500 transition hover:bg-white/[0.06] hover:text-white"
          >
            <LogOut size={17} />
          </button>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpen(false);
  }, [pathname]);

  if (loading || !user) {
    return (
      <div className="ambient flex min-h-screen items-center justify-center">
        <div className="w-64 space-y-3">
          <Skeleton className="h-10" />
          <Skeleton className="h-4 w-40" />
        </div>
        {/* Children stay in the tree (so Next can validate them) but are hidden; data hooks wait for a signed-in user. */}
        <div hidden>{children}</div>
      </div>
    );
  }

  return (
    <div className="ambient min-h-screen text-white selection:bg-violet-500/30">
      <aside className="fixed left-0 top-0 z-30 hidden h-screen w-[250px] border-r border-white/[0.07] bg-[#0c0d16] lg:block">
        <SidebarBody />
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <aside className="fade-up absolute left-0 top-0 h-full w-[280px] overflow-y-auto border-r border-white/[0.07] bg-[#0c0d16]">
            <button onClick={() => setOpen(false)} aria-label="Close menu" className="absolute right-3 top-3 rounded-lg p-2 text-gray-400 hover:bg-white/[0.06]">
              <X size={18} />
            </button>
            <SidebarBody onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="lg:pl-[250px]">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-white/[0.07] bg-[#0a0b12]/85 px-4 backdrop-blur-xl sm:px-8 lg:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-xl border border-white/[0.07] p-2.5 text-gray-300 hover:bg-white/[0.05]">
            <Menu size={19} />
          </button>
          <Brand />
        </header>
        <main className="mx-auto max-w-[1400px] px-4 py-7 sm:px-8 sm:py-9">{children}</main>
      </div>
    </div>
  );
}
