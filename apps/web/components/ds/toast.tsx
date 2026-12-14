"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";

type ToastTone = "success" | "danger" | "info";
type ToastItem = { id: number; tone: ToastTone; text: string };

const ToastContext = createContext<((text: string, tone?: ToastTone) => void) | null>(null);

/**
 * Short confirmations ("saved") that do not move focus. Errors that block a form stay as an
 * Alert next to the form; a toast is only for news the user can safely miss.
 */
export function ToastProvider({ children, closeLabel }: { children: ReactNode; closeLabel: string }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback(
    (text: string, tone: ToastTone = "success") => {
      const id = next.current++;
      setItems((all) => [...all.slice(-2), { id, tone, text }]);
      window.setTimeout(() => dismiss(id), tone === "danger" ? 8000 : 5000);
    },
    [dismiss],
  );
  const value = useMemo(() => push, [push]);
  const icon = { success: <CheckCircle2 className="text-success" />, danger: <XCircle className="text-danger" />, info: <Info className="text-info" /> };
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-3 bottom-3 z-50 flex flex-col items-center gap-2 sm:inset-x-auto sm:end-4 sm:items-end">
        {items.map((t) => (
          <div
            key={t.id}
            role={t.tone === "danger" ? "alert" : "status"}
            className="pointer-events-auto flex w-full max-w-sm items-start gap-2.5 rounded-[var(--radius-lg)] border border-border bg-surface-elevated px-3 py-2.5 text-body-sm text-text shadow-[var(--shadow-lg)] animate-rise-in"
          >
            <span aria-hidden="true" className="mt-0.5 inline-flex [&_svg]:size-[18px]">
              {icon[t.tone]}
            </span>
            <p className="min-w-0 flex-1">{t.text}</p>
            <button type="button" onClick={() => dismiss(t.id)} aria-label={closeLabel} className="-m-2 inline-flex size-9 items-center justify-center rounded-[var(--radius-sm)] text-text-muted hover:text-text">
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

/** Returns a function that shows a toast; a no-op outside the provider (e.g. in a unit test). */
export function useToast() {
  return useContext(ToastContext) ?? (() => undefined);
}
