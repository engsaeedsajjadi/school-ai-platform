import type { ReactNode } from "react";
import Link from "next/link";

import type { Tone } from "../ui";

const ICON_TONES: Record<Tone, string> = {
  neutral: "bg-surface-muted text-text-muted",
  primary: "bg-primary-soft text-primary",
  success: "bg-success-bg text-success",
  warning: "bg-warning-bg text-warning",
  danger: "bg-danger-bg text-danger",
  info: "bg-info-bg text-info",
};

/**
 * One figure read from the server, with what it counts. Nothing here invents a trend: a change
 * is shown only when the caller passes one it computed from real data.
 */
export function StatCard({
  label,
  value,
  hint,
  icon,
  tone = "primary",
  href,
  hrefLabel,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: Tone;
  /** Where the figure comes from, e.g. the section that lists the items. */
  href?: string;
  hrefLabel?: string;
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <p className="text-body-sm font-medium text-text-muted">{label}</p>
        {icon ? (
          <span aria-hidden="true" className={`inline-flex size-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] [&_svg]:size-[18px] ${ICON_TONES[tone]}`}>
            {icon}
          </span>
        ) : null}
      </div>
      <p className="numeric mt-1 text-h1 text-text">{value}</p>
      {hint ? <p className="mt-1 text-caption text-text-muted">{hint}</p> : null}
      {href && hrefLabel ? <p className="mt-2 text-caption font-semibold text-primary">{hrefLabel}</p> : null}
    </>
  );
  const cls =
    "block min-w-0 rounded-[var(--radius-lg)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] transition-[box-shadow,border-color] duration-[var(--motion-base)]";
  if (href)
    return (
      <a href={href} className={`${cls} hover:border-primary/40 hover:shadow-[var(--shadow-md)]`}>
        {body}
      </a>
    );
  return <div className={cls}>{body}</div>;
}

/** Initials in a circle. The name is the accessible text unless the avatar sits beside it. */
export function Avatar({ name, size = "md", decorative = false }: { name: string; size?: "sm" | "md" | "lg"; decorative?: boolean }) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0] ?? "")
    .join("‌");
  const s = { sm: "size-8 text-caption", md: "size-10 text-body-sm", lg: "size-14 text-h3" }[size];
  return (
    <span
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": name })}
      className={`inline-flex shrink-0 items-center justify-center rounded-full bg-primary-soft font-bold text-primary ${s}`}
    >
      {initials || "?"}
    </span>
  );
}

/** A list of label and value pairs, e.g. a profile or a record's details. */
export function DescriptionList({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map((it) => (
        <div key={it.label} className="min-w-0">
          <dt className="text-caption text-text-muted">{it.label}</dt>
          <dd className="text-body-sm font-medium break-words text-text">{it.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A link styled as a card row, for shortcuts to a page or section the user can open. */
export function LinkCard({ href, title, description, icon, external = false }: { href: string; title: string; description?: string; icon?: ReactNode; external?: boolean }) {
  const inner = (
    <>
      {icon ? (
        <span aria-hidden="true" className="inline-flex size-10 shrink-0 items-center justify-center rounded-[var(--radius-md)] bg-primary-soft text-primary [&_svg]:size-5">
          {icon}
        </span>
      ) : null}
      <span className="min-w-0">
        <span className="block text-h4 text-text">{title}</span>
        {description ? <span className="block text-body-sm text-text-muted">{description}</span> : null}
      </span>
    </>
  );
  const cls =
    "flex items-center gap-3 rounded-[var(--radius-lg)] border border-border bg-surface p-4 shadow-[var(--shadow-card)] transition-[box-shadow,border-color] duration-[var(--motion-base)] hover:border-primary/40 hover:shadow-[var(--shadow-md)]";
  return external ? (
    <a href={href} className={cls}>
      {inner}
    </a>
  ) : (
    <Link href={href} className={cls}>
      {inner}
    </Link>
  );
}
