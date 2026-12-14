import type { ReactNode } from "react";
import { AlertOctagon, Inbox, RotateCw } from "lucide-react";

import { Button } from "../ui";

/** A calm empty list: what would be here, and the one action that fills it, if there is one. */
export function EmptyState({
  title,
  description,
  icon,
  action,
}: {
  title: string;
  description?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-border px-4 py-8 text-center">
      <span
        aria-hidden="true"
        className="inline-flex size-11 items-center justify-center rounded-full bg-surface-muted text-text-muted [&_svg]:size-5"
      >
        {icon ?? <Inbox />}
      </span>
      <p className="text-h4 text-text">{title}</p>
      {description ? <p className="max-w-md text-body-sm text-text-muted">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

/** A failed load, with the server's message and a way to try again. */
export function ErrorState({ title, message, onRetry, retryLabel }: { title: string; message?: string; onRetry?: () => void; retryLabel: string }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-2 rounded-[var(--radius-md)] border border-danger/30 bg-danger-bg px-4 py-6 text-center">
      <AlertOctagon aria-hidden="true" className="size-6 text-danger" />
      <p className="text-h4 text-danger">{title}</p>
      {message ? <p className="max-w-md text-body-sm text-text">{message}</p> : null}
      {onRetry ? (
        <Button variant="secondary" size="sm" icon={<RotateCw />} onClick={onRetry}>
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}

/** Placeholder bars while content loads. The label is read once; the bars are hidden. */
export function Skeleton({ lines = 3, label }: { lines?: number; label: string }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-2.5">
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }, (_, i) => (
        <span
          key={i}
          aria-hidden="true"
          className="skeleton block h-3.5 rounded-full"
          style={{ width: `${100 - ((i * 17) % 45)}%` }}
        />
      ))}
    </div>
  );
}

/** A labelled bar for a real ratio (never a made-up score). */
export function Progress({
  value,
  max = 100,
  label,
  valueText,
  tone = "primary",
}: {
  value: number;
  max?: number;
  label: string;
  /** What a screen reader says for the value, e.g. "3 of 5 lessons". */
  valueText?: string;
  tone?: "primary" | "success" | "warning" | "danger";
}) {
  const pct = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  const bar = { primary: "bg-primary", success: "bg-success", warning: "bg-warning", danger: "bg-danger" }[tone];
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2 text-caption">
        <span className="font-medium text-text">{label}</span>
        {valueText ? <span className="numeric text-text-muted">{valueText}</span> : null}
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={value}
        aria-valuetext={valueText}
        className="h-2 overflow-hidden rounded-full bg-surface-muted"
      >
        <div className={`h-full rounded-full ${bar} transition-[width] duration-[var(--motion-slow)] ease-[var(--ease-standard)]`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
