"use client";

import { forwardRef, useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes } from "react";
import { Search, X } from "lucide-react";

import { controlClass, FieldMessages } from "../ui";

/**
 * A button with only an icon. The label is required: it is the accessible name and the hover
 * tooltip, so no icon button is ever unnamed.
 */
export const IconButton = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { label: string; icon: ReactNode; tone?: "default" | "onDark"; badge?: number }
>(function IconButton({ label, icon, tone = "default", badge, className, ...props }, ref) {
  const colors =
    tone === "onDark"
      ? "text-sidebar-text hover:bg-sidebar-active"
      : "text-text-muted hover:bg-surface-muted hover:text-text";
  return (
    <button
      ref={ref}
      type="button"
      aria-label={label}
      title={label}
      {...props}
      className={`relative inline-flex size-11 shrink-0 items-center justify-center rounded-[var(--radius-md)] transition-colors duration-[var(--motion-fast)] disabled:opacity-50 [&_svg]:size-5 ${colors} ${className ?? ""}`}
    >
      <span aria-hidden="true" className="inline-flex">
        {icon}
      </span>
      {badge ? (
        <span
          aria-hidden="true"
          className="numeric absolute end-1 top-1 inline-flex min-w-5 items-center justify-center rounded-full bg-danger px-1 text-[11px] leading-5 font-bold text-on-danger"
        >
          {badge > 99 ? "99+" : badge}
        </span>
      ) : null}
    </button>
  );
});

export function Textarea({
  id,
  label,
  error,
  hint,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { id: string; label: string; error?: string; hint?: string }) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-label text-text">
        {label}
      </label>
      <textarea
        id={id}
        rows={4}
        {...rest}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={`${controlClass} py-2 leading-7`}
      />
      <FieldMessages id={id} error={error} hint={hint} />
    </div>
  );
}

/** A checkbox or radio with its label in one 44px-tall target. */
export function Check({
  label,
  description,
  type = "checkbox",
  ...input
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: ReactNode; description?: ReactNode; type?: "checkbox" | "radio" }) {
  const auto = useId();
  const id = input.id ?? auto;
  return (
    <label htmlFor={id} className="flex min-h-11 cursor-pointer items-start gap-3 py-2 has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60">
      <input
        {...input}
        id={id}
        type={type}
        aria-labelledby={`${id}-label`}
        aria-describedby={description ? `${id}-desc` : input["aria-describedby"]}
        className="mt-1 size-[18px] shrink-0 accent-[var(--color-primary)]"
      />
      <span className="min-w-0">
        <span id={`${id}-label`} className="block text-body-sm font-medium text-text">
          {label}
        </span>
        {description ? (
          <span id={`${id}-desc`} className="block text-caption text-text-muted">
            {description}
          </span>
        ) : null}
      </span>
    </label>
  );
}

/** An on/off switch: a checkbox with role="switch", so it keeps native keyboard and form use. */
export function Switch({ label, description, ...input }: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "role"> & { label: ReactNode; description?: ReactNode }) {
  const auto = useId();
  const id = input.id ?? auto;
  return (
    <label htmlFor={id} className="flex min-h-11 cursor-pointer items-center justify-between gap-4 py-2 has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60">
      <span className="min-w-0">
        <span id={`${id}-label`} className="block text-body-sm font-medium text-text">
          {label}
        </span>
        {description ? (
          <span id={`${id}-desc`} className="block text-caption text-text-muted">
            {description}
          </span>
        ) : null}
      </span>
      <span className="relative inline-flex shrink-0">
        <input
          {...input}
          id={id}
          type="checkbox"
          role="switch"
          aria-labelledby={`${id}-label`}
          aria-describedby={description ? `${id}-desc` : undefined}
          className="peer absolute inset-0 z-10 size-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        />
        <span
          aria-hidden="true"
          className="h-6 w-11 rounded-full border border-border-strong/60 bg-surface-muted transition-colors duration-[var(--motion-base)] peer-checked:border-primary peer-checked:bg-primary peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--color-focus)]"
        />
        <span
          aria-hidden="true"
          className="absolute top-1 size-4 rounded-full bg-surface shadow-[var(--shadow-xs)] transition-[inset-inline-start] duration-[var(--motion-base)] ease-[var(--ease-emphasized)] start-1 peer-checked:start-6"
        />
      </span>
    </label>
  );
}

/** A search box with an icon and a clear button. The label is visually hidden, not missing. */
export function SearchInput({
  id,
  label,
  value,
  onValueChange,
  clearLabel,
  ...rest
}: Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  id: string;
  label: string;
  value: string;
  onValueChange: (v: string) => void;
  clearLabel: string;
}) {
  return (
    <div className="relative min-w-0 flex-1">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <Search aria-hidden="true" className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-text-muted" />
      <input
        id={id}
        type="search"
        value={value}
        onChange={(e) => onValueChange(e.target.value)}
        {...rest}
        className={`${controlClass} ps-9 pe-11 [&::-webkit-search-cancel-button]:hidden`}
      />
      {value ? (
        <button
          type="button"
          onClick={() => onValueChange("")}
          aria-label={clearLabel}
          className="absolute end-0 top-0 inline-flex size-11 items-center justify-center text-text-muted hover:text-text"
        >
          <X aria-hidden="true" className="size-4" />
        </button>
      ) : null}
    </div>
  );
}
