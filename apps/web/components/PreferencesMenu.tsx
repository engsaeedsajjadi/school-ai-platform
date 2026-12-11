"use client";

import { tr, type Theme } from "@/lib/i18n";

import { usePreferences } from "./PreferencesProvider";

const themes: { value: Theme; fa: string; en: string }[] = [
  { value: "system", fa: "مطابق سیستم", en: "System" },
  { value: "light", fa: "روشن", en: "Light" },
  { value: "dark", fa: "تیره", en: "Dark" },
];

/** Language switch and theme choice, shown in the header and on the sign-in page. */
export function PreferencesMenu() {
  const { locale, theme, choose } = usePreferences();
  const control =
    "min-h-11 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-sm text-text hover:bg-surface-muted";
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        className={control}
        // Named in the language it switches to, so a reader of either language can find it.
        lang={locale === "fa" ? "en" : "fa"}
        onClick={() => choose({ locale: locale === "fa" ? "en" : "fa" })}
      >
        {locale === "fa" ? "English" : "فارسی"}
      </button>
      <label className="sr-only" htmlFor="theme-choice">
        {tr("حالت نمایش", "Appearance")}
      </label>
      <select
        id="theme-choice"
        className={control}
        value={theme}
        onChange={(e) => choose({ theme: e.target.value as Theme })}
      >
        {themes.map((t) => (
          <option key={t.value} value={t.value}>
            {tr(t.fa, t.en)}
          </option>
        ))}
      </select>
    </div>
  );
}
