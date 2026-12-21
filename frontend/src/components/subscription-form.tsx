"use client";

import { useState, type FormEvent } from "react";
import { patch, post } from "@/lib/api";
import { CATEGORIES } from "@/lib/format";
import type { BillingCycle, Subscription, SubStatus } from "@/lib/types";
import { Button, ErrorBox, Field, Input, Modal, Select } from "@/components/ui";

export function SubscriptionFormModal({
  open,
  initial,
  onClose,
  onSaved,
}: {
  open: boolean;
  initial: Subscription | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  return (
    <Modal open={open} title={initial ? "Edit subscription" : "Add subscription"} onClose={onClose}>
      {/* key remounts the form so state resets whenever a different subscription is opened */}
      <Form key={initial?.id ?? "new"} initial={initial} onClose={onClose} onSaved={onSaved} />
    </Modal>
  );
}

function Form({ initial, onClose, onSaved }: { initial: Subscription | null; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(initial?.name ?? "");
  const [category, setCategory] = useState(initial?.category ?? "Entertainment");
  const [amount, setAmount] = useState(initial ? String(initial.amount) : "");
  const [cycle, setCycle] = useState<BillingCycle>(initial?.billing_cycle ?? "monthly");
  const [status, setStatus] = useState<SubStatus>(initial?.status ?? "active");
  const [renewal, setRenewal] = useState(initial?.next_renewal ?? "");
  const [notes, setNotes] = useState(initial?.notes ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const body = {
      name: name.trim(),
      category,
      amount: Number(amount).toFixed(2),
      billing_cycle: cycle,
      status,
      next_renewal: renewal || null,
      notes: notes.trim() || null,
    };
    try {
      if (initial) await patch(`/subscriptions/${initial.id}`, body);
      else await post("/subscriptions", body);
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
      <Field label="Name">
        <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={255} placeholder="e.g. Netflix" autoFocus />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Amount">
          <Input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} required placeholder="0.00" />
        </Field>
        <Field label="Billed">
          <Select value={cycle} onChange={(e) => setCycle(e.target.value as BillingCycle)}>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
            <option value="yearly">Yearly</option>
          </Select>
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Category">
          <Select value={category} onChange={(e) => setCategory(e.target.value)}>
            {[...new Set([category, ...CATEGORIES])].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
        </Field>
        <Field label="Status">
          <Select value={status} onChange={(e) => setStatus(e.target.value as SubStatus)}>
            <option value="active">Active</option>
            <option value="paused">Paused</option>
            <option value="cancelled">Cancelled</option>
          </Select>
        </Field>
      </div>
      <Field label="Next renewal date" hint="Optional. Worthly rolls it forward automatically each billing cycle.">
        <Input type="date" value={renewal} onChange={(e) => setRenewal(e.target.value)} />
      </Field>
      <Field label="Notes">
        <Input value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={2000} placeholder="Optional" />
      </Field>
      <div className="flex gap-3 pt-2">
        <Button type="submit" loading={busy} className="flex-1">
          {initial ? "Save changes" : "Add subscription"}
        </Button>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
