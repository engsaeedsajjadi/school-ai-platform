"use client";

import { Languages, Monitor, Moon, Sun } from "lucide-react";

import { tr, type Theme } from "@/lib/i18n";

import { usePreferences } from "./PreferencesProvider";

const themes: { value: Theme; fa: string; en: string }[] = [
  { value: "system", fa: "مطابق سیستم", en: "System" },
  { value: "light", fa: "روشن", en: "Light" },
  { value: "dark", fa: "تیره", en: "Dark" },
];

/**
 * Language switch and theme choice, shown in the header and on the sign-in page. On a narrow
 * screen only their icons show; their names stay the same for screen readers and tests.
 */
export function PreferencesMenu({ compact = false }: { compact?: boolean }) {
  const { locale, theme, choose } = usePreferences();
  const control =
    "inline-flex min-h-11 items-center gap-2 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-body-sm font-medium text-text transition-colors hover:bg-surface-muted";
  const ThemeIcon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor;
  const hideText = compact ? "sr-only md:not-sr-only" : "";
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        className={`${control} ${compact ? "max-md:w-11 max-md:justify-center max-md:px-0" : ""}`}
        // Named in the language it switches to, so a reader of either language can find it.
        lang={locale === "fa" ? "en" : "fa"}
        onClick={() => choose({ locale: locale === "fa" ? "en" : "fa" })}
      >
        <Languages aria-hidden="true" className="size-4 shrink-0" />
        <span className={hideText}>{locale === "fa" ? "English" : "فارسی"}</span>
      </button>
      <label className="sr-only" htmlFor="theme-choice">
        {tr("حالت نمایش", "Appearance")}
      </label>
      <span className="relative inline-flex">
        <ThemeIcon aria-hidden="true" className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-text-muted" />
        <select
          id="theme-choice"
          className={`${control} cursor-pointer ps-9 ${compact ? "max-md:w-11 max-md:pe-0 max-md:text-transparent" : ""}`}
          value={theme}
          onChange={(e) => choose({ theme: e.target.value as Theme })}
        >
          {themes.map((t) => (
            <option key={t.value} value={t.value} className="text-text">
              {tr(t.fa, t.en)}
            </option>
          ))}
        </select>
      </span>
    </div>
  );
}
