"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Download, KeyRound, Shield, Trash2, User as UserIcon } from "lucide-react";
import { api, patch, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Preferences } from "@/lib/types";
import { Button, Card, ErrorBox, Field, Input, PageHeader, SectionTitle, Select } from "@/components/ui";

function Notice({ ok, msg }: { ok: boolean; msg: string | null }) {
  if (!msg) return null;
  return ok ? <p role="status" className="text-sm text-emerald-400">{msg}</p> : <ErrorBox message={msg} />;
}

function Toggle({ label, desc, checked, onChange }: { label: string; desc: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 py-3">
      <span>
        <span className="block text-sm text-gray-200">{label}</span>
        <span className="mt-0.5 block text-xs text-gray-500">{desc}</span>
      </span>
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-1 h-5 w-5 accent-violet-500" />
    </label>
  );
}

export default function SettingsPage() {
  const { user, prefs, setPrefs, refreshUser, logout } = useAuth();
  const router = useRouter();

  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [profileMsg, setProfileMsg] = useState<{ ok: boolean; msg: string } | null>(null);

  const [budget, setBudget] = useState(prefs?.monthly_budget != null ? String(prefs.monthly_budget) : "");
  const [prefMsg, setPrefMsg] = useState<{ ok: boolean; msg: string } | null>(null);

  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; msg: string } | null>(null);

  const [delPw, setDelPw] = useState("");
  const [dangerMsg, setDangerMsg] = useState<{ ok: boolean; msg: string } | null>(null);

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    try {
      await patch("/settings/profile", { name, email });
      await refreshUser();
      setProfileMsg({ ok: true, msg: "Profile updated." });
    } catch (err) {
      setProfileMsg({ ok: false, msg: err instanceof Error ? err.message : "Failed" });
    }
  }

  async function savePrefs(change: Partial<Preferences> & { clear_monthly_budget?: boolean }) {
    try {
      const p = await patch<Preferences>("/settings/preferences", change);
      setPrefs(p);
      setPrefMsg({ ok: true, msg: "Preferences saved." });
    } catch (err) {
      setPrefMsg({ ok: false, msg: err instanceof Error ? err.message : "Failed" });
    }
  }

  async function changePw(e: FormEvent) {
    e.preventDefault();
    try {
      await post("/settings/password", { current_password: curPw, new_password: newPw });
      setCurPw("");
      setNewPw("");
      setPwMsg({ ok: true, msg: "Password changed." });
    } catch (err) {
      setPwMsg({ ok: false, msg: err instanceof Error ? err.message : "Failed" });
    }
  }

  async function exportData() {
    try {
      const data = await api<unknown>("/settings/export");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "worthly-export.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDangerMsg({ ok: false, msg: err instanceof Error ? err.message : "Export failed" });
    }
  }

  async function clearTransactions() {
    if (!window.confirm("Delete all imported transactions and import history? Your subscriptions are kept.")) return;
    try {
      await api("/settings/transactions", { method: "DELETE" });
      setDangerMsg({ ok: true, msg: "Imported transactions deleted." });
    } catch (err) {
      setDangerMsg({ ok: false, msg: err instanceof Error ? err.message : "Failed" });
    }
  }

  async function deleteAccount(e: FormEvent) {
    e.preventDefault();
    if (!window.confirm("Permanently delete your account and ALL data? This cannot be undone.")) return;
    try {
      await post("/settings/delete-account", { password: delPw });
      logout();
      router.replace("/register");
    } catch (err) {
      setDangerMsg({ ok: false, msg: err instanceof Error ? err.message : "Failed" });
    }
  }

  return (
    <div className="fade-up mx-auto max-w-3xl space-y-6">
      <PageHeader title="Settings" subtitle="Your profile, preferences and privacy controls." />

      <Card>
        <SectionTitle title="Profile" action={<UserIcon size={18} className="text-violet-300" />} />
        <form onSubmit={saveProfile} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} /></Field>
            <Field label="Email"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
          </div>
          <Notice ok={!!profileMsg?.ok} msg={profileMsg?.msg ?? null} />
          <Button type="submit">Save profile</Button>
        </form>
      </Card>

      <Card>
        <SectionTitle title="Preferences" />
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Currency">
            <Select value={prefs?.currency ?? "INR"} onChange={(e) => savePrefs({ currency: e.target.value })}>
              {["INR", "USD", "EUR", "GBP", "AUD", "CAD", "SGD", "AED", "JPY"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
          </Field>
          <Field label="Renewal reminder (days before)">
            <Input type="number" min={0} max={60} defaultValue={prefs?.renewal_reminder_days ?? 7} onBlur={(e) => savePrefs({ renewal_reminder_days: Number(e.target.value) })} />
          </Field>
          <Field label="Monthly subscription budget" hint="Optional. Worthly warns when you exceed it.">
            <Input
              type="number"
              min={0}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              onBlur={() => (budget ? savePrefs({ monthly_budget: Number(budget) }) : savePrefs({ clear_monthly_budget: true }))}
            />
          </Field>
        </div>
        <div className="mt-3 divide-y divide-white/[0.05]">
          <Toggle label="Generate insights" desc="Analyse your data to find waste and savings." checked={prefs?.insights_enabled ?? true} onChange={(v) => savePrefs({ insights_enabled: v })} />
          <Toggle label="Renewal reminders" desc="Preference stored now; email delivery is not set up yet." checked={prefs?.email_reminders ?? true} onChange={(v) => savePrefs({ email_reminders: v })} />
        </div>
        <div className="mt-2"><Notice ok={!!prefMsg?.ok} msg={prefMsg?.msg ?? null} /></div>
      </Card>

      <Card>
        <SectionTitle title="Password" action={<KeyRound size={18} className="text-violet-300" />} />
        <form onSubmit={changePw} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Current password"><Input type="password" value={curPw} onChange={(e) => setCurPw(e.target.value)} required autoComplete="current-password" /></Field>
            <Field label="New password" hint="At least 8 characters."><Input type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} required minLength={8} maxLength={128} autoComplete="new-password" /></Field>
          </div>
          <Notice ok={!!pwMsg?.ok} msg={pwMsg?.msg ?? null} />
          <Button type="submit" variant="outline">Change password</Button>
        </form>
      </Card>

      <Card>
        <SectionTitle title="Privacy & data" subtitle="Worthly never collects bank credentials. Your data is only ever used for your own account." action={<Shield size={18} className="text-violet-300" />} />
        <Toggle label="Share anonymous usage analytics" desc="Off by default. Currently nothing is collected either way." checked={prefs?.share_anonymous_analytics ?? false} onChange={(v) => savePrefs({ share_anonymous_analytics: v })} />
        <div className="mt-4 flex flex-wrap gap-3">
          <Button variant="outline" onClick={exportData}><Download size={15} /> Export my data</Button>
          <Button variant="danger" onClick={clearTransactions}><Trash2 size={15} /> Delete imported transactions</Button>
        </div>
        <div className="mt-5"><Notice ok={!!dangerMsg?.ok} msg={dangerMsg?.msg ?? null} /></div>
      </Card>

      <Card className="!border-rose-500/20">
        <SectionTitle title="Delete account" subtitle="Permanently removes your account and everything in it." />
        <form onSubmit={deleteAccount} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Field label="Confirm with your password"><Input type="password" value={delPw} onChange={(e) => setDelPw(e.target.value)} required autoComplete="current-password" /></Field>
          </div>
          <Button type="submit" variant="danger">Delete account</Button>
        </form>
      </Card>
    </div>
  );
}
