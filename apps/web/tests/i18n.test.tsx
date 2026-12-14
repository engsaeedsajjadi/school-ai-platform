import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/components/AuthProvider";
import { PreferencesMenu } from "@/components/PreferencesMenu";
import { PreferencesProvider } from "@/components/PreferencesProvider";
import { formatJalaliDate, toPersianDigits } from "@/lib/date";
import { localized, PREFS_KEY, setPrefs, tr } from "@/lib/i18n";
import { messageFor, roleLabels } from "@/lib/messages";

afterEach(() => {
  setPrefs({ locale: "fa", theme: "system" });
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("locale-aware text", () => {
  it("answers in the active language", () => {
    expect(tr("سلام", "Hello")).toBe("سلام");
    expect(roleLabels.teacher).toBe("معلم");
    expect(toPersianDigits(12)).toBe("۱۲");
    expect(formatJalaliDate("2026-12-10T08:00:00Z")).toBe("۱۹ آذر ۱۴۰۵");
    setPrefs({ locale: "en", theme: "system" });
    expect(tr("سلام", "Hello")).toBe("Hello");
    expect(roleLabels.teacher).toBe("Teacher");
    expect(messageFor("forbidden")).toBe("You are not allowed to do this.");
    expect(toPersianDigits(12)).toBe("12");
    expect(formatJalaliDate("2026-12-10T08:00:00Z")).toBe("19 Azar 1405 AP"); // Jalali in English too (D-111)
    expect(document.documentElement.lang).toBe("en");
    expect(document.documentElement.dir).toBe("ltr");
  });

  it("keeps the two label maps in step", () => {
    const labels = localized({ a: "الف", b: "ب" }, { a: "A", b: "B" });
    expect(Object.keys(labels)).toEqual(["a", "b"]);
    setPrefs({ locale: "en", theme: "dark" });
    expect({ ...labels }).toEqual({ a: "A", b: "B" });
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(JSON.parse(window.localStorage.getItem(PREFS_KEY) ?? "{}")).toEqual({ locale: "en", theme: "dark" });
  });
});

describe("preferences menu", () => {
  it("switches language and theme on this device when signed out", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "unauthorized" } }), { status: 401, headers: { "content-type": "application/json" } }),
    );
    render(
      <AuthProvider>
        <PreferencesProvider>
          <PreferencesMenu />
        </PreferencesProvider>
      </AuthProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(document.documentElement.dir).toBe("ltr");
    expect(await screen.findByRole("button", { name: "فارسی" })).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Appearance"), "dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    // Signed out: nothing is sent to the account.
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/auth/me"))).toBe(false);
  });
});
