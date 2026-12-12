"use client";

import { useState } from "react";

import { ApiError } from "@/lib/api";
import { toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { errorText, type Notice } from "../tenant/shared";
import { Alert } from "../ui";

/** One busy key at a time, a notice for the result, and a reload after success (given the result). */
export function useAct(after?: (result: string) => Promise<unknown> | void, opts: { quietSuccess?: boolean } = {}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  async function act(key: string, fn: () => Promise<string>): Promise<boolean> {
    setBusy(key);
    setNotice(null);
    try {
      const text = await fn();
      await after?.(text);
      // quietSuccess: the caller shows the result itself (an error still shows here).
      if (!opts.quietSuccess) setNotice({ tone: "success", text });
      return true;
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
      return false;
    } finally {
      setBusy(null);
    }
  }
  const view = notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null;
  return { busy, act, notice: view, setNotice };
}

export function n(v: unknown): string {
  const s = typeof v === "number" ? v.toLocaleString("en-US") : String(v ?? "—");
  return tr(toPersianDigits(s), s);
}

export function pct(v: unknown): string {
  return typeof v === "number" ? n(`${Math.round(v * 1000) / 10}%`) : "—";
}

export function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-[var(--radius-md)] bg-surface-muted p-3">
      <span className="text-xs text-text-muted">{label}</span>
      <span className="text-lg font-bold">{value}</span>
    </div>
  );
}

export function TextArea({ id, label, value, onChange, rows = 3 }: { id: string; label: string; value: string; onChange: (v: string) => void; rows?: number }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text"
      />
    </div>
  );
}

export function Check({ id, label, checked, onChange }: { id: string; label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label htmlFor={id} className="flex min-h-11 items-center gap-2 text-sm">
      <input id={id} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="size-4" />
      {label}
    </label>
  );
}

/** A form check failed before anything was sent; shown with the usual "not valid" message. */
export function invalidInput(): ApiError {
  return new ApiError(422, "validation_error", "Invalid input", null);
}
