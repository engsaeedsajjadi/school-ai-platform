"use client";

/**
 * Date entry in the school calendar (Solar Hijri), D-111. Browsers' own date pickers
 * (`type="date"`, `type="datetime-local"`) only know the Gregorian calendar, so no form uses
 * them: a date is typed as "1405/09/23" (Persian or Latin digits) or picked from a Jalali month
 * grid, and a time as "08:30". The value a form receives is unchanged: Jalali text for
 * `JalaliDateField`, and an ISO date or a `datetime-local` string ("2026-12-14T08:30", the
 * browser's local time) for `JalaliDateTimeField`, so storage and the API stay as they were.
 */
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import {
  addDays,
  formatJalaliMonth,
  isoDateIn,
  jalaliInputValue,
  jalaliMonthOf,
  jalaliMonthRange,
  jalaliParts,
  parseJalaliDate,
  shiftJalaliMonth,
  toLatinDigits,
  toPersianDigits,
} from "@/lib/date";
import { activeLocale, tr } from "@/lib/i18n";

const inputClass =
  "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base text-text placeholder:text-text-muted aria-[invalid=true]:border-danger";

/** Saturday first, as on Iranian calendars. */
const WEEKDAYS_FA = ["ش", "ی", "د", "س", "چ", "پ", "ج"];
const WEEKDAYS_EN = ["Sa", "Su", "Mo", "Tu", "We", "Th", "Fr"];

/** Column of an ISO date in a Saturday-first week (0 = Saturday). */
function weekColumn(isoDate: string): number {
  return (new Date(`${isoDate}T00:00:00Z`).getUTCDay() + 1) % 7;
}

/** Jalali text typed so far -> ISO date (null while it is not a real date). */
function isoOf(text: string): string | null {
  return text.trim() ? parseJalaliDate(text) : null;
}

/** "8:5", "۰۸:۳۰", "0830" -> "08:30"; null if it is not a time of day. */
export function parseClock(text: string): string | null {
  const t = toLatinDigits(text.trim());
  const m = /^(\d{1,2})(?::|\.|٫)?(\d{2})$/.exec(t) ?? /^(\d{1,2})$/.exec(t);
  if (!m) return null;
  const h = Number(m[1]);
  const min = m[2] === undefined ? 0 : Number(m[2]);
  if (h > 23 || min > 59) return null;
  return `${String(h).padStart(2, "0")}:${String(min).padStart(2, "0")}`;
}

function CalendarPopover({
  selected,
  onPick,
  onClose,
  labelledBy,
}: {
  selected: string | null;
  onPick: (isoDate: string) => void;
  onClose: () => void;
  labelledBy: string;
}) {
  const today = isoDateIn();
  const [month, setMonth] = useState(() => jalaliMonthOf(selected ? `${selected}T12:00:00Z` : new Date(), selected ? "UTC" : undefined));
  const [focusDay, setFocusDay] = useState<string>(() => selected ?? today);
  const grid = useRef<HTMLDivElement>(null);
  const { from, to } = jalaliMonthRange(month.year, month.month);
  const days: string[] = [];
  for (let d = from; d <= to; d = addDays(d, 1)) days.push(d);
  const lead = weekColumn(from);
  const weekdays = activeLocale() === "en" ? WEEKDAYS_EN : WEEKDAYS_FA;

  useEffect(() => {
    grid.current?.querySelector<HTMLButtonElement>(`[data-day="${focusDay}"]`)?.focus();
  }, [focusDay, month]);

  function move(next: string) {
    const p = jalaliParts(`${next}T12:00:00Z`, "UTC");
    if (p.year !== month.year || p.month !== month.month) setMonth({ year: p.year, month: p.month });
    setFocusDay(next);
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    // The page is right-to-left in Persian: the left arrow moves to the next day there.
    const rtl = document.documentElement.dir === "rtl";
    const steps: Record<string, number> = {
      ArrowLeft: rtl ? 1 : -1,
      ArrowRight: rtl ? -1 : 1,
      ArrowUp: -7,
      ArrowDown: 7,
    };
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key in steps) {
      e.preventDefault();
      move(addDays(focusDay, steps[e.key]!));
    } else if (e.key === "PageUp" || e.key === "PageDown") {
      e.preventDefault();
      const m = shiftJalaliMonth(month, e.key === "PageUp" ? -1 : 1);
      setMonth(m);
      setFocusDay(jalaliMonthRange(m.year, m.month).from);
    }
  }

  const navButton = "min-h-9 min-w-9 rounded-[var(--radius-md)] border border-border px-2 text-sm hover:bg-surface-muted";
  return (
    <div
      role="dialog"
      aria-modal="false"
      aria-labelledby={labelledBy}
      onKeyDown={onKey}
      className="absolute z-20 mt-1 w-72 rounded-[var(--radius-lg)] border border-border bg-surface p-3 shadow-[var(--shadow-card)]"
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <button type="button" className={navButton} aria-label={tr("ماه قبل", "Previous month")} onClick={() => setMonth(shiftJalaliMonth(month, -1))}>
          ‹
        </button>
        <p className="text-sm font-bold" aria-live="polite">
          {formatJalaliMonth(month.year, month.month)}
        </p>
        <button type="button" className={navButton} aria-label={tr("ماه بعد", "Next month")} onClick={() => setMonth(shiftJalaliMonth(month, 1))}>
          ›
        </button>
      </div>
      <div ref={grid} role="grid" aria-label={formatJalaliMonth(month.year, month.month)} className="grid grid-cols-7 gap-1 text-center text-sm">
        {weekdays.map((w) => (
          <span key={w} role="columnheader" className="py-1 text-xs text-text-muted">
            {w}
          </span>
        ))}
        {Array.from({ length: lead }, (_, i) => (
          <span key={`lead-${i}`} aria-hidden="true" />
        ))}
        {days.map((d) => {
          const isSelected = d === selected;
          const isToday = d === today;
          return (
            <button
              key={d}
              type="button"
              data-day={d}
              role="gridcell"
              aria-selected={isSelected}
              aria-current={isToday ? "date" : undefined}
              tabIndex={d === focusDay ? 0 : -1}
              onClick={() => onPick(d)}
              className={`min-h-9 rounded-[var(--radius-md)] ${
                isSelected ? "bg-primary text-on-primary" : isToday ? "border border-primary" : "hover:bg-surface-muted"
              }`}
            >
              {toPersianDigits(jalaliParts(`${d}T12:00:00Z`, "UTC").day)}
            </button>
          );
        })}
      </div>
      <div className="mt-2 flex justify-between gap-2">
        <button type="button" className={navButton} onClick={() => onPick(today)}>
          {tr("امروز", "Today")}
        </button>
        <button type="button" className={navButton} onClick={onClose}>
          {tr("بستن", "Close")}
        </button>
      </div>
    </div>
  );
}

/** Text box for a Jalali date plus a calendar button. `value` is the typed Jalali text. */
function JalaliDateInput({
  id,
  value,
  onChange,
  invalid,
  describedBy,
  calendarLabel,
  placeholder,
}: {
  id: string;
  value: string;
  onChange: (text: string) => void;
  invalid?: boolean;
  describedBy?: string;
  calendarLabel: string;
  placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    function outside(e: MouseEvent) {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  function close() {
    setOpen(false);
    button.current?.focus();
  }

  return (
    <div ref={box} className="relative flex gap-2">
      <input
        id={id}
        dir="ltr"
        inputMode="numeric"
        autoComplete="off"
        placeholder={placeholder ?? tr("۱۴۰۵/۰۹/۲۳", "1405/09/23")}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={invalid ? true : undefined}
        aria-describedby={describedBy}
        className={inputClass}
      />
      <button
        ref={button}
        type="button"
        aria-label={calendarLabel}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-[var(--radius-md)] border border-border hover:bg-surface-muted"
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M16 3v4M8 3v4M3 10h18" />
        </svg>
      </button>
      {open ? (
        <>
          <span id={titleId} className="sr-only">
            {calendarLabel}
          </span>
          <CalendarPopover
            selected={isoOf(value)}
            labelledBy={titleId}
            onClose={close}
            onPick={(d) => {
              onChange(toPersianDigits(jalaliInputValue(d)));
              close();
            }}
          />
        </>
      ) : null}
    </div>
  );
}

function FieldFrame({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && !error ? (
        <p id={`${id}-hint`} className="text-xs text-text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function describedBy(id: string, error?: string, hint?: string): string | undefined {
  return [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
}

/**
 * A Jalali date typed as text, with a calendar. The form keeps the text and parses it with
 * `parseJalaliDate` on submit, as the date fields always did.
 */
export function JalaliDateField({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  placeholder,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (text: string) => void;
  error?: string;
  hint?: string;
  placeholder?: string;
}) {
  return (
    <FieldFrame id={id} label={label} error={error} hint={hint}>
      <JalaliDateInput
        id={id}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        invalid={Boolean(error)}
        describedBy={describedBy(id, error, hint)}
        calendarLabel={tr("انتخاب از تقویم", "Pick from the calendar")}
      />
    </FieldFrame>
  );
}

/** Split a form value into Jalali text and clock text. */
function splitValue(value: string, withTime: boolean): { date: string; time: string } {
  if (!value) return { date: "", time: "" };
  const [isoDate = "", clock = ""] = withTime ? value.split("T") : [value];
  if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return { date: "", time: "" };
  return { date: toPersianDigits(jalaliInputValue(isoDate)), time: toPersianDigits(clock.slice(0, 5)) };
}

/**
 * A date (and by default a time) entered in the Jalali calendar for a form that keeps an ISO
 * value: "YYYY-MM-DDTHH:mm" (`datetime-local`, browser time) or, with `withTime={false}`,
 * "YYYY-MM-DD". While the entry is incomplete or not a real date the form receives "".
 */
export function JalaliDateTimeField({
  id,
  label,
  value,
  onChange,
  error,
  hint,
  withTime = true,
  defaultTime = "08:00",
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  hint?: string;
  withTime?: boolean;
  defaultTime?: string;
}) {
  const [text, setText] = useState(() => splitValue(value, withTime));
  const emitted = useRef(value);

  // A value set by the form itself (reset, edit another item) replaces what was typed.
  useEffect(() => {
    if (value !== emitted.current) {
      emitted.current = value;
      setText(splitValue(value, withTime));
    }
  }, [value, withTime]);

  const isoDate = isoOf(text.date);
  const clock = text.time.trim() ? parseClock(text.time) : null;
  const typedBad =
    (text.date.trim() !== "" && isoDate === null) || (withTime && text.time.trim() !== "" && clock === null);
  const ownError = typedBad
    ? withTime
      ? tr("تاریخ را شمسی مثل ۱۴۰۵/۰۹/۲۳ و ساعت را مثل ۰۸:۳۰ بنویسید.", "Write the date in the Jalali calendar, e.g. 1405/09/23, and the time as 08:30.")
      : tr("تاریخ را شمسی مثل ۱۴۰۵/۰۹/۲۳ بنویسید.", "Write the date in the Jalali calendar, e.g. 1405/09/23.")
    : undefined;
  const shownError = error ?? ownError;

  function update(next: { date: string; time: string }) {
    let { time } = next;
    const nextIso = isoOf(next.date);
    // Picking a date first fills a usual school hour, which the user can change.
    if (withTime && nextIso && !time.trim() && !text.time.trim()) time = toPersianDigits(defaultTime);
    const full = { date: next.date, time };
    setText(full);
    const c = time.trim() ? parseClock(time) : null;
    const out = !nextIso ? "" : withTime ? (c ? `${nextIso}T${c}` : "") : nextIso;
    emitted.current = out;
    if (out !== value) onChange(out);
  }

  const timeId = `${id}-time`;
  return (
    <FieldFrame id={id} label={label} error={shownError} hint={hint}>
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1 basis-48">
          <JalaliDateInput
            id={id}
            value={text.date}
            onChange={(date) => update({ ...text, date })}
            invalid={Boolean(shownError)}
            describedBy={describedBy(id, shownError, hint)}
            calendarLabel={tr("انتخاب از تقویم", "Pick from the calendar")}
          />
        </div>
        {withTime ? (
          <div className="w-28">
            <label htmlFor={timeId} className="sr-only">
              {tr("ساعت", "Time")}
            </label>
            <input
              id={timeId}
              dir="ltr"
              inputMode="numeric"
              autoComplete="off"
              placeholder={tr("۰۸:۳۰", "08:30")}
              value={text.time}
              onChange={(e) => update({ ...text, time: e.target.value })}
              onBlur={() => {
                const c = parseClock(text.time);
                if (c) setText((t) => ({ ...t, time: toPersianDigits(c) }));
              }}
              aria-invalid={shownError ? true : undefined}
              className={inputClass}
            />
          </div>
        ) : null}
      </div>
    </FieldFrame>
  );
}
