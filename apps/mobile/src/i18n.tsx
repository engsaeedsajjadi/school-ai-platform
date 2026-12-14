/**
 * Persian first, English second, the same way the web app words things (tr(fa, en)).
 * Layout direction follows the language on the root view, so a switch needs no restart.
 */
import { createContext, useContext, type ReactNode } from "react";

export type Lang = "fa" | "en";

const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";

/** Western digits in a string or number become Persian ones (for fa only). */
export function toPersianDigits(value: string | number): string {
  return String(value).replace(/[0-9]/g, (d) => PERSIAN_DIGITS[Number(d)]!);
}

/** Persian or Arabic-Indic digits typed on a phone keyboard become Western ones. */
export function toLatinDigits(value: string): string {
  return value.replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
}

/** 0 = Saturday … 6 = Friday, as the school week counts (MyTimetableEntry.weekday). */
export function schoolWeekday(d: Date): number {
  return (d.getDay() + 1) % 7;
}

export type Translator = {
  lang: Lang;
  rtl: boolean;
  t: (fa: string, en: string) => string;
  num: (n: string | number) => string;
  /** A date and time in the school's calendar, Solar Hijri in both languages (D-111). */
  dateTime: (iso: string) => string;
  date: (iso: string) => string;
  time: (iso: string) => string;
  /** "in 2 hours" / "3 days ago", rounded to the largest whole unit. */
  relative: (iso: string, now?: number) => string;
};

export function translator(lang: Lang, timeZone?: string): Translator {
  const locale = lang === "fa" ? "fa-IR-u-ca-persian-nu-arabext" : "en-GB-u-ca-persian-nu-latn";
  const fmt = (opts: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(locale, { timeZone, ...opts });
  const dt = fmt({ dateStyle: "medium", timeStyle: "short" });
  const d = fmt({ dateStyle: "medium" });
  const tm = fmt({ timeStyle: "short" });
  const rel = new Intl.RelativeTimeFormat(lang === "fa" ? "fa" : "en", { numeric: "auto" });
  return {
    lang,
    rtl: lang === "fa",
    t: (fa, en) => (lang === "fa" ? fa : en),
    num: (n) => (lang === "fa" ? toPersianDigits(n) : String(n)),
    dateTime: (iso) => dt.format(new Date(iso)),
    date: (iso) => d.format(new Date(iso)),
    time: (iso) => tm.format(new Date(iso)),
    relative: (iso, now = Date.now()) => {
      const secs = Math.round((new Date(iso).getTime() - now) / 1000);
      const units: [Intl.RelativeTimeFormatUnit, number][] = [
        ["day", 86400],
        ["hour", 3600],
        ["minute", 60],
      ];
      for (const [unit, size] of units) if (Math.abs(secs) >= size) return rel.format(Math.trunc(secs / size), unit);
      return rel.format(0, "minute");
    },
  };
}

const I18n = createContext<Translator>(translator("fa"));

export function I18nProvider({ lang, children }: { lang: Lang; children: ReactNode }) {
  return <I18n.Provider value={translator(lang)}>{children}</I18n.Provider>;
}

export const useT = (): Translator => useContext(I18n);
