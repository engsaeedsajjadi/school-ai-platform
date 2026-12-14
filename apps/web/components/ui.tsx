import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";

/**
 * Base controls shared by every page. Their props stay stable, so every existing call site keeps
 * working; new options are additive. Colors come only from the tokens in app/globals.css.
 * Larger pieces of the design system live in components/ds.
 */

export function Card({
  title,
  children,
  actions,
  id,
  description,
  icon,
}: {
  title: string;
  children: ReactNode;
  actions?: ReactNode;
  id?: string;
  /** One line under the title that says what the card is for. */
  description?: ReactNode;
  /** A Lucide icon element shown before the title, decorative. */
  icon?: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-label={title}
      className="min-w-0 rounded-[var(--radius-lg)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] sm:p-5"
    >
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          {icon ? (
            <span
              aria-hidden="true"
              className="mt-0.5 inline-flex size-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] bg-primary-soft text-primary [&>svg]:size-[18px]"
            >
              {icon}
            </span>
          ) : null}
          <div className="min-w-0">
            <h2 className="text-h3 text-text">{title}</h2>
            {description ? <p className="mt-0.5 text-body-sm text-text-muted">{description}</p> : null}
          </div>
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </header>
      {children}
    </section>
  );
}

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "subtle";
export type ButtonSize = "sm" | "md" | "lg";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: "bg-primary text-on-primary shadow-[var(--shadow-xs)] hover:bg-primary-strong",
  secondary: "border border-border-strong/50 bg-surface text-text shadow-[var(--shadow-xs)] hover:bg-surface-muted",
  ghost: "border border-border bg-transparent text-text hover:bg-surface-muted",
  danger: "bg-danger text-on-danger shadow-[var(--shadow-xs)] hover:opacity-90",
  subtle: "bg-primary-soft text-primary hover:bg-surface-muted",
};

// Every size keeps a 44px touch target (WCAG 2.5.8 and the platform guides); sm only tightens
// the padding and the type.
const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: "min-h-11 px-3 text-body-sm",
  md: "min-h-11 px-4 text-body-sm",
  lg: "min-h-12 px-5 text-body",
};

export function buttonClass(variant: ButtonVariant = "primary", size: ButtonSize = "md", extra = "") {
  return [
    "inline-flex items-center justify-center gap-2 rounded-[var(--radius-md)] font-semibold",
    "transition-[background-color,color,box-shadow,opacity] duration-[var(--motion-fast)] ease-[var(--ease-standard)]",
    "disabled:cursor-not-allowed disabled:opacity-55 [&_svg]:size-4 [&_svg]:shrink-0",
    BUTTON_VARIANTS[variant],
    BUTTON_SIZES[size],
    extra,
  ]
    .filter(Boolean)
    .join(" ");
}

export function Button({
  variant = "primary",
  size = "md",
  busy = false,
  icon,
  children,
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  busy?: boolean;
  /** A Lucide icon element shown before the label, decorative. */
  icon?: ReactNode;
}) {
  const lead = busy ? <Loader2 className="animate-spin" /> : icon;
  return (
    <button {...props} disabled={props.disabled || busy} aria-busy={busy} className={buttonClass(variant, size, className)}>
      {lead ? (
        <span aria-hidden="true" className="inline-flex">
          {lead}
        </span>
      ) : null}
      {children}
    </button>
  );
}

/** Classes of a text-like control, for inputs, selects and text areas outside the helpers here. */
export const controlClass =
  "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border-strong/45 bg-surface px-3 text-base text-text " +
  "shadow-[var(--shadow-xs)] transition-[border-color,box-shadow] duration-[var(--motion-fast)] " +
  "placeholder:text-text-muted hover:border-border-strong focus-visible:border-primary " +
  "disabled:cursor-not-allowed disabled:bg-surface-muted disabled:opacity-70 aria-[invalid=true]:border-danger";

export function FieldMessages({ id, error, hint }: { id: string; error?: string; hint?: string }) {
  return (
    <>
      {hint && !error ? (
        <p id={`${id}-hint`} className="text-caption text-text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="flex items-center gap-1 text-caption font-medium text-danger">
          <XCircle aria-hidden="true" className="size-3.5 shrink-0" />
          {error}
        </p>
      ) : null}
    </>
  );
}

export function Field({
  id,
  label,
  error,
  hint,
  ...input
}: InputHTMLAttributes<HTMLInputElement> & { id: string; label: string; error?: string; hint?: string }) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-label text-text">
        {label}
      </label>
      <input
        id={id}
        {...input}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={controlClass}
      />
      <FieldMessages id={id} error={error} hint={hint} />
    </div>
  );
}

export type Tone = "neutral" | "primary" | "success" | "warning" | "danger" | "info";
export type AlertTone = "danger" | "success" | "warning" | "info";

const ALERT_TONES: Record<AlertTone, { cls: string; icon: ReactNode }> = {
  danger: { cls: "border-danger/30 bg-danger-bg text-danger", icon: <XCircle /> },
  success: { cls: "border-success/30 bg-success-bg text-success", icon: <CheckCircle2 /> },
  warning: { cls: "border-warning/30 bg-warning-bg text-warning", icon: <AlertTriangle /> },
  info: { cls: "border-info/30 bg-info-bg text-info", icon: <Info /> },
};

export function Alert({ children, tone = "danger", title }: { children: ReactNode; tone?: AlertTone; title?: string }) {
  const t = ALERT_TONES[tone];
  // Only an error interrupts a screen reader; the other tones are announced politely.
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={`flex items-start gap-2.5 rounded-[var(--radius-md)] border px-3 py-2.5 text-body-sm ${t.cls}`}
    >
      <span aria-hidden="true" className="mt-0.5 inline-flex shrink-0 [&_svg]:size-[18px]">
        {t.icon}
      </span>
      <div className="min-w-0 flex-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        {children}
      </div>
    </div>
  );
}

export function Select({
  id,
  label,
  error,
  hint,
  children,
  ...select
}: SelectHTMLAttributes<HTMLSelectElement> & { id: string; label: string; error?: string; hint?: string; children: ReactNode }) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-label text-text">
        {label}
      </label>
      <select
        id={id}
        {...select}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={`${controlClass} cursor-pointer`}
      >
        {children}
      </select>
      <FieldMessages id={id} error={error} hint={hint} />
    </div>
  );
}

const BADGE_TONES: Record<Tone, string> = {
  neutral: "bg-surface-muted text-text-muted",
  primary: "bg-primary-soft text-primary",
  success: "bg-success-bg text-success",
  warning: "bg-warning-bg text-warning",
  danger: "bg-danger-bg text-danger",
  info: "bg-info-bg text-info",
};

export function Badge({ children, tone = "neutral", dot = false }: { children: ReactNode; tone?: Tone; dot?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-caption font-semibold whitespace-nowrap ${BADGE_TONES[tone]}`}
    >
      {dot ? <span aria-hidden="true" className="size-1.5 rounded-full bg-current" /> : null}
      {children}
    </span>
  );
}
