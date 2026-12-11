import { describe, expect, it } from "vitest";

import { formatJalaliDate, formatJalaliDateTime, jalaliParts, toPersianDigits } from "@/lib/date";

describe("Jalali date utility", () => {
  it("converts Nowruz correctly", () => {
    // 1 Farvardin 1404 = 21 March 2025 (Tehran).
    expect(jalaliParts("2025-03-21T12:00:00Z")).toEqual({ year: 1404, month: 1, day: 1 });
  });

  it("applies the Tehran day boundary to UTC instants", () => {
    // 21:00 UTC on 20 March is already 00:30 on 21 March in Tehran (UTC+03:30).
    expect(jalaliParts("2025-03-20T21:00:00Z")).toEqual({ year: 1404, month: 1, day: 1 });
    expect(jalaliParts("2025-03-20T20:00:00Z")).toEqual({ year: 1403, month: 12, day: 30 });
    // The same instant in UTC is still the last day of 1403.
    expect(jalaliParts("2025-03-20T21:00:00Z", "UTC")).toEqual({ year: 1403, month: 12, day: 30 });
  });

  it("handles a Jalali leap year end (30 Esfand 1403)", () => {
    expect(jalaliParts("2025-03-20T08:00:00Z")).toEqual({ year: 1403, month: 12, day: 30 });
  });

  it("formats with Persian digits and month names", () => {
    expect(formatJalaliDate("2025-03-21T12:00:00Z")).toBe("۱ فروردین ۱۴۰۴");
    expect(formatJalaliDateTime("2025-03-21T12:00:00Z")).toContain("۱۵:۳۰");
  });

  it("rejects invalid input instead of rendering garbage", () => {
    expect(() => formatJalaliDate("not a date")).toThrow(RangeError);
  });

  it("converts digits", () => {
    expect(toPersianDigits("2025-12")).toBe("۲۰۲۵-۱۲");
  });
});

describe("Jalali date input", () => {
  it("converts Jalali calendar dates to ISO dates", async () => {
    const { jalaliToIsoDate, parseJalaliDate } = await import("@/lib/date");
    expect(jalaliToIsoDate(1404, 1, 1)).toBe("2025-03-21");
    expect(jalaliToIsoDate(1405, 7, 1)).toBe("2026-09-23");
    expect(jalaliToIsoDate(1403, 12, 30)).toBe("2025-03-20"); // leap year
    expect(jalaliToIsoDate(1404, 12, 30)).toBeNull(); // 1404 is not a leap year
    expect(jalaliToIsoDate(1405, 13, 1)).toBeNull();
    expect(parseJalaliDate("۱۴۰۵/۰۷/۰۱")).toBe("2026-09-23");
    expect(parseJalaliDate("1405-7-1")).toBe("2026-09-23");
    expect(parseJalaliDate("1405/07")).toBeNull();
    expect(parseJalaliDate("hello")).toBeNull();
  });

  it("round-trips every day of a year", async () => {
    const { jalaliInputValue, parseJalaliDate } = await import("@/lib/date");
    const start = Date.UTC(2026, 2, 21);
    for (let i = 0; i < 366; i++) {
      const iso = new Date(start + i * 86_400_000).toISOString().slice(0, 10);
      expect(parseJalaliDate(jalaliInputValue(iso))).toBe(iso);
    }
  });

  it("shows API calendar dates without a time-zone shift", async () => {
    const { formatJalaliDay } = await import("@/lib/date");
    expect(formatJalaliDay("2026-09-23")).toBe("۱ مهر ۱۴۰۵");
  });
});
