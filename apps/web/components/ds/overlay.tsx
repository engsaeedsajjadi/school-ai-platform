"use client";

import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { X } from "lucide-react";

/**
 * Modal and drawer use the native <dialog> element: it traps focus, closes on Escape, makes the
 * page behind it inert and returns focus to the opener, so no focus library is needed.
 */
function useDialog(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal?.();
    if (!open && d.open) d.close();
  }, [open]);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    const cancel = (e: Event) => {
      e.preventDefault();
      onClose();
    };
    d.addEventListener("cancel", cancel);
    return () => d.removeEventListener("cancel", cancel);
  }, [onClose]);
  // A click on the backdrop (the dialog box itself, outside its content) closes it.
  const onClick = useCallback(
    (e: React.MouseEvent<HTMLDialogElement>) => {
      if (e.target === ref.current) onClose();
    },
    [onClose],
  );
  return { ref, onClick };
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  closeLabel,
  size = "md",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  closeLabel: string;
  size?: "sm" | "md" | "lg";
}) {
  const { ref, onClick } = useDialog(open, onClose);
  const titleId = useId();
  const w = { sm: "max-w-md", md: "max-w-xl", lg: "max-w-3xl" }[size];
  return (
    <dialog
      ref={ref}
      onClick={onClick}
      aria-labelledby={titleId}
      className={`m-auto w-[calc(100%-2rem)] ${w} rounded-[var(--radius-xl)] border border-border bg-surface p-0 text-text shadow-[var(--shadow-lg)] backdrop:bg-overlay open:animate-rise-in`}
    >
      {open ? (
        <div className="flex max-h-[85dvh] flex-col">
          <header className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
            <div>
              <h2 id={titleId} className="text-h3">
                {title}
              </h2>
              {description ? <p className="mt-0.5 text-body-sm text-text-muted">{description}</p> : null}
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label={closeLabel}
              className="-me-2 inline-flex size-11 shrink-0 items-center justify-center rounded-[var(--radius-md)] text-text-muted hover:bg-surface-muted hover:text-text"
            >
              <X aria-hidden="true" className="size-5" />
            </button>
          </header>
          <div className="overflow-y-auto px-5 py-4">{children}</div>
          {footer ? <footer className="flex flex-wrap justify-end gap-2 border-t border-border px-5 py-3">{footer}</footer> : null}
        </div>
      ) : null}
    </dialog>
  );
}

/** A panel that slides in from the reading start (the right in Persian); used for the phone menu. */
export function Drawer({
  open,
  onClose,
  title,
  children,
  closeLabel,
  tone = "surface",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  closeLabel: string;
  tone?: "surface" | "sidebar";
}) {
  const { ref, onClick } = useDialog(open, onClose);
  const titleId = useId();
  const colors = tone === "sidebar" ? "bg-sidebar text-sidebar-text" : "bg-surface text-text";
  return (
    <dialog
      ref={ref}
      onClick={onClick}
      aria-labelledby={titleId}
      className={`my-0 ms-0 me-auto h-dvh max-h-dvh w-[min(20rem,88vw)] max-w-none border-0 p-0 shadow-[var(--shadow-lg)] backdrop:bg-overlay open:animate-drawer-in ${colors}`}
    >
      {open ? (
        <div className="flex h-full flex-col">
          <header className="flex items-center justify-between gap-3 px-4 py-3">
            <h2 id={titleId} className="text-h4">
              {title}
            </h2>
            <button
              type="button"
              onClick={onClose}
              aria-label={closeLabel}
              className={`inline-flex size-11 items-center justify-center rounded-[var(--radius-md)] ${tone === "sidebar" ? "hover:bg-sidebar-active" : "hover:bg-surface-muted"}`}
            >
              <X aria-hidden="true" className="size-5" />
            </button>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        </div>
      ) : null}
    </dialog>
  );
}

/**
 * A disclosure popover anchored to a button: opens on click, closes on Escape, on a click
 * outside or when focus leaves it, and returns focus to its button on Escape.
 */
export function Popover({
  label,
  trigger,
  children,
  align = "end",
  panelLabel,
  width = "w-80",
}: {
  /** Accessible name of the trigger button. */
  label: string;
  trigger: (props: { open: boolean }) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: "start" | "end";
  panelLabel: string;
  width?: string;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  const close = useCallback(() => setOpen(false), []);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div
      ref={box}
      className="relative"
      onBlur={(e) => {
        if (open && box.current && e.relatedTarget && !box.current.contains(e.relatedTarget as Node)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        aria-label={label}
        title={label}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((o) => !o)}
        className="relative inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-[var(--radius-md)] text-text-muted transition-colors hover:bg-surface-muted hover:text-text"
      >
        {trigger({ open })}
      </button>
      {open ? (
        <div
          id={panelId}
          role="region"
          aria-label={panelLabel}
          className={`absolute top-full z-40 mt-2 ${width} max-w-[calc(100vw-1.5rem)] rounded-[var(--radius-lg)] border border-border bg-surface-elevated text-text shadow-[var(--shadow-lg)] animate-rise-in ${align === "end" ? "end-0" : "start-0"}`}
        >
          {children(close)}
        </div>
      ) : null}
    </div>
  );
}

/** Text shown on hover and focus. The trigger keeps its own accessible name; this adds a description. */
export function Tooltip({ text, children }: { text: string; children: ReactNode }) {
  const id = useId();
  return (
    <span className="group relative inline-flex" aria-describedby={id}>
      {children}
      <span
        id={id}
        role="tooltip"
        className="pointer-events-none absolute bottom-full start-1/2 z-50 mb-2 hidden -translate-x-1/2 rounded-[var(--radius-sm)] bg-brand px-2 py-1 text-caption whitespace-nowrap text-surface shadow-[var(--shadow-md)] group-focus-within:block group-hover:block rtl:translate-x-1/2"
      >
        {text}
      </span>
    </span>
  );
}
