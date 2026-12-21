"use client";

import Link from "next/link";
import { useCallback, useRef, useState, type DragEvent } from "react";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, History, ShieldCheck, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useGet } from "@/lib/use-api";
import { fmtDate, useMoney } from "@/lib/format";
import type { ColumnMapping, ImportPreview, ImportResult } from "@/lib/types";
import { Badge, Button, Card, ErrorBox, Field, PageHeader, SectionTitle, Select } from "@/components/ui";

const MAX_MB = 5;
type Step = "choose" | "preview" | "importing" | "done";

export default function ImportPage() {
  const { fmt } = useMoney();
  const history = useGet<ImportResult[]>("/import/history");
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [step, setStep] = useState<Step>("choose");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [amountSign, setAmountSign] = useState("auto");
  const [dateOrder, setDateOrder] = useState("auto");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);

  const buildForm = useCallback(
    (f: File, m: ColumnMapping | null, sign: string, order: string) => {
      const form = new FormData();
      form.append("file", f);
      if (m) form.append("column_mapping", JSON.stringify(m));
      form.append("amount_sign", sign);
      form.append("date_order", order);
      return form;
    },
    [],
  );

  const runPreview = useCallback(
    async (f: File, m: ColumnMapping | null, sign: string, order: string) => {
      setBusy(true);
      setError(null);
      try {
        const p = await api<ImportPreview>("/import/preview", { method: "POST", form: buildForm(f, m, sign, order) });
        setPreview(p);
        setMapping(p.mapping);
        setStep("preview");
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not read this file");
        setStep("choose");
        setPreview(null);
      } finally {
        setBusy(false);
      }
    },
    [buildForm],
  );

  function pick(f: File | undefined | null) {
    if (!f) return;
    setError(null);
    setResult(null);
    if (!/\.(csv|txt)$/i.test(f.name)) return setError("Please choose a .csv file.");
    if (f.size > MAX_MB * 1024 * 1024) return setError(`That file is larger than ${MAX_MB} MB.`);
    setFile(f);
    setAmountSign("auto");
    setDateOrder("auto");
    runPreview(f, null, "auto", "auto");
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDrag(false);
    pick(e.dataTransfer.files?.[0]);
  }

  async function doImport() {
    if (!file) return;
    setStep("importing");
    setError(null);
    try {
      const r = await api<ImportResult>("/import", { method: "POST", form: buildForm(file, mapping, amountSign, dateOrder) });
      setResult(r);
      setStep("done");
      history.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed");
      setStep("preview");
    }
  }

  function reset() {
    setFile(null);
    setPreview(null);
    setResult(null);
    setError(null);
    setStep("choose");
    if (inputRef.current) inputRef.current.value = "";
  }

  const setMap = (k: keyof ColumnMapping, v: string) => {
    if (!file || !mapping) return;
    const next = { ...mapping, [k]: v || null };
    setMapping(next);
    runPreview(file, next, amountSign, dateOrder);
  };

  const mapSelect = (label: string, k: keyof ColumnMapping, optional?: boolean) => (
    <Field label={label} key={k}>
      <Select value={mapping?.[k] ?? ""} onChange={(e) => setMap(k, e.target.value)}>
        {optional && <option value="">— none —</option>}
        {!optional && !mapping?.[k] && <option value="">Choose a column…</option>}
        {preview?.headers.map((h) => (
          <option key={h} value={h}>
            {h}
          </option>
        ))}
      </Select>
    </Field>
  );

  return (
    <div className="fade-up">
      <PageHeader
        title="Import transactions"
        subtitle="Upload a CSV exported from your bank or card. Worthly validates it, skips duplicates, and detects recurring payments."
      />

      <div className="mb-6 flex items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4 text-sm text-gray-400">
        <ShieldCheck size={18} className="mt-0.5 shrink-0 text-emerald-400" />
        <p>
          Your file is processed by your own Worthly server. Worthly never asks for bank logins, and income rows are skipped — only spending and refunds are stored. You can delete imported data any time in Settings.
        </p>
      </div>

      {error && (
        <div className="mb-5">
          <ErrorBox message={error} />
        </div>
      )}

      {step === "done" && result ? (
        <Card holo>
          <div className="flex items-center gap-3">
            <CheckCircle2 className="text-emerald-400" size={26} />
            <div>
              <h3 className="text-lg font-semibold">Import complete</h3>
              <p className="text-sm text-gray-500">{result.filename}</p>
            </div>
          </div>
          <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {[
              ["Imported", result.imported_rows],
              ["Duplicates skipped", result.duplicate_rows],
              ["Rows with errors", result.failed_rows],
              ["New subscriptions found", result.detected_subscriptions],
            ].map(([l, v]) => (
              <div key={l as string} className="rounded-xl bg-black/20 p-4">
                <p className="text-2xl font-bold">{v}</p>
                <p className="mt-1 text-xs text-gray-500">{l}</p>
              </div>
            ))}
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/subscriptions" className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white">
              Review detected subscriptions
            </Link>
            <Link href="/" className="rounded-xl border border-white/[0.09] px-5 py-3 text-sm text-gray-300 hover:bg-white/[0.04]">
              Go to dashboard
            </Link>
            <Button variant="ghost" onClick={reset}>
              Import another file
            </Button>
          </div>
        </Card>
      ) : step === "importing" ? (
        <Card>
          <div className="flex flex-col items-center py-14 text-center" role="status">
            <div className="h-10 w-10 animate-spin rounded-full border-2 border-violet-400/20 border-t-violet-400" />
            <p className="mt-5 font-medium">Importing and analysing…</p>
            <p className="mt-1 text-sm text-gray-500">Saving transactions, skipping duplicates and detecting recurring payments.</p>
          </div>
        </Card>
      ) : (
        <>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
            className={`rounded-2xl border border-dashed p-8 text-center transition-colors ${drag ? "border-violet-400/60 bg-violet-500/[0.07]" : "border-white/[0.14] bg-white/[0.02]"}`}
          >
            <input ref={inputRef} type="file" accept=".csv,text/csv" className="sr-only" id="csv-input" onChange={(e) => pick(e.target.files?.[0])} />
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-violet-500/10 text-violet-300">
              {file ? <FileSpreadsheet size={26} /> : <Upload size={26} />}
            </div>
            {file ? (
              <p className="font-medium text-white">
                {file.name} <span className="text-sm font-normal text-gray-500">({(file.size / 1024).toFixed(0)} KB)</span>
              </p>
            ) : (
              <p className="font-medium text-white">Drag a CSV here, or choose a file</p>
            )}
            <p className="mt-1 text-sm text-gray-500">CSV up to {MAX_MB} MB · needs a date, a description and an amount (or debit/credit) column</p>
            <label htmlFor="csv-input" className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-xl border border-white/[0.09] px-4 py-2.5 text-sm text-gray-200 transition hover:border-violet-400/30 hover:bg-white/[0.04]">
              {file ? "Choose a different file" : "Choose file"}
            </label>
            {busy && <p className="mt-4 text-sm text-violet-300" role="status">Reading file…</p>}
          </div>

          {preview && step === "preview" && (
            <div className="mt-6 space-y-6">
              <Card>
                <SectionTitle title="Column mapping" subtitle="We guessed these from your headers — adjust if anything looks wrong." />
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {mapSelect("Date", "date")}
                  {mapSelect("Description", "description")}
                  {mapSelect("Amount", "amount", true)}
                  {mapSelect("Debit / withdrawal", "debit", true)}
                  {mapSelect("Credit / deposit", "credit", true)}
                  <div className="grid grid-cols-1 gap-4">
                    <Field label="Amount sign">
                      <Select
                        value={amountSign}
                        onChange={(e) => {
                          setAmountSign(e.target.value);
                          if (file) runPreview(file, mapping, e.target.value, dateOrder);
                        }}
                      >
                        <option value="auto">Auto-detect (found: {preview.amount_convention.replaceAll("_", " ")})</option>
                        <option value="negative_is_spend">Spending is negative</option>
                        <option value="positive_is_spend">Spending is positive</option>
                      </Select>
                    </Field>
                    <Field label="Date order">
                      <Select
                        value={dateOrder}
                        onChange={(e) => {
                          setDateOrder(e.target.value);
                          if (file) runPreview(file, mapping, amountSign, e.target.value);
                        }}
                      >
                        <option value="auto">Auto-detect</option>
                        <option value="dayfirst">Day first (31/12/2026)</option>
                        <option value="monthfirst">Month first (12/31/2026)</option>
                      </Select>
                    </Field>
                  </div>
                </div>
              </Card>

              <Card>
                <SectionTitle
                  title="Preview"
                  subtitle={`${preview.valid_rows} valid spending rows of ${preview.total_rows}`}
                  action={
                    <div className="flex flex-wrap gap-2">
                      {preview.skipped_income_rows > 0 && <Badge tone="gray">{preview.skipped_income_rows} income rows skipped</Badge>}
                      {preview.errors.length > 0 && <Badge tone="orange">{preview.errors.length} rows with problems</Badge>}
                    </div>
                  }
                />
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[560px] text-left text-sm">
                    <thead className="text-xs uppercase tracking-wide text-gray-500">
                      <tr>
                        <th className="pb-3 pr-4 font-medium">Date</th>
                        <th className="pb-3 pr-4 font-medium">Description</th>
                        <th className="pb-3 pr-4 font-medium">Merchant</th>
                        <th className="pb-3 text-right font-medium">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.05]">
                      {preview.preview.map((r) => (
                        <tr key={r.row}>
                          <td className="whitespace-nowrap py-2.5 pr-4 text-gray-400">{fmtDate(r.date, { day: "numeric", month: "short", year: "numeric" })}</td>
                          <td className="max-w-[260px] truncate py-2.5 pr-4 text-gray-300">{r.description}</td>
                          <td className="py-2.5 pr-4 text-gray-400">{r.merchant}</td>
                          <td className={`whitespace-nowrap py-2.5 text-right font-medium ${r.is_refund ? "text-emerald-400" : "text-gray-200"}`}>
                            {r.is_refund ? "−" : ""}
                            {fmt(Math.abs(r.amount))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {preview.valid_rows > preview.preview.length && <p className="mt-3 text-xs text-gray-500">Showing the first {preview.preview.length} rows.</p>}

                {preview.errors.length > 0 && (
                  <details className="mt-5 rounded-xl border border-orange-500/15 bg-orange-500/[0.05] p-4 text-sm">
                    <summary className="flex cursor-pointer items-center gap-2 text-orange-300">
                      <AlertTriangle size={15} /> {preview.errors.length} row(s) will be skipped
                    </summary>
                    <ul className="mt-3 max-h-40 space-y-1 overflow-y-auto text-xs text-gray-400">
                      {preview.errors.map((e, i) => (
                        <li key={i}>
                          Row {e.row}: {e.error}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}

                <div className="mt-6 flex flex-wrap gap-3">
                  <Button onClick={doImport} disabled={preview.valid_rows === 0 || busy}>
                    <Upload size={16} /> Import {preview.valid_rows} transactions
                  </Button>
                  <Button variant="outline" onClick={reset}>
                    Cancel
                  </Button>
                </div>
              </Card>
            </div>
          )}
        </>
      )}

      <Card className="mt-8">
        <SectionTitle title="Import history" action={<History size={18} className="text-violet-300" />} />
        {history.data && history.data.length > 0 ? (
          <ul className="divide-y divide-white/[0.05]">
            {history.data.map((h) => (
              <li key={h.id} className="flex flex-wrap items-center gap-x-6 gap-y-1 py-3 text-sm">
                <span className="min-w-0 flex-1 truncate font-medium text-gray-200">{h.filename}</span>
                <span className="text-gray-500">{fmtDate(h.created_at, { day: "numeric", month: "short", year: "numeric" })}</span>
                <span className="text-gray-400">{h.imported_rows} imported</span>
                <span className="text-gray-500">{h.duplicate_rows} duplicates</span>
                <span className="text-gray-500">{h.detected_subscriptions} new subs</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-gray-500">{history.loading ? "Loading…" : "No imports yet."}</p>
        )}
      </Card>
    </div>
  );
}

