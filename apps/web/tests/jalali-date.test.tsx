import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { JalaliDateField, JalaliDateTimeField, parseClock } from "@/components/JalaliDate";
import { formatGregorianMonthSpan, formatJalaliDate, recentGregorianMonths } from "@/lib/date";
import { setPrefs } from "@/lib/i18n";

afterEach(() => setPrefs({ locale: "fa", theme: "system" }));

function DateTimeHarness({ initial = "", withTime = true }: { initial?: string; withTime?: boolean }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <JalaliDateTimeField id="when" label="زمان شروع" value={value} onChange={setValue} withTime={withTime} />
      <output data-testid="value">{value}</output>
      <button type="button" onClick={() => setValue("")}>
        reset
      </button>
    </>
  );
}

describe("Jalali date entry (D-111)", () => {
  it("parses clock times in Persian or Latin digits", () => {
    expect(parseClock("۸:۳۰")).toBe("08:30");
    expect(parseClock("0830")).toBe("08:30");
    expect(parseClock("14")).toBe("14:00");
    expect(parseClock("24:00")).toBeNull();
    expect(parseClock("8:7")).toBeNull();
  });

  it("turns a typed Jalali date and time into the form's datetime-local value", async () => {
    const user = userEvent.setup();
    render(<DateTimeHarness />);
    const date = screen.getByLabelText("زمان شروع");
    expect(date.getAttribute("type")).not.toBe("datetime-local");
    await user.type(date, "۱۴۰۵/۰۹/۲۳");
    // A usual school hour is filled once the date is complete.
    expect((screen.getByLabelText("ساعت") as HTMLInputElement).value).toBe("۰۸:۰۰");
    expect(screen.getByTestId("value").textContent).toBe("2026-12-14T08:00");
    const time = screen.getByLabelText("ساعت");
    await user.clear(time);
    await user.type(time, "۱۰:۴۵");
    expect(screen.getByTestId("value").textContent).toBe("2026-12-14T10:45");
  });

  it("shows an existing value in Jalali and follows a reset by the form", async () => {
    const user = userEvent.setup();
    render(<DateTimeHarness initial="2026-03-21T09:15" />);
    expect((screen.getByLabelText("زمان شروع") as HTMLInputElement).value).toBe("۱۴۰۵/۰۱/۰۱");
    expect((screen.getByLabelText("ساعت") as HTMLInputElement).value).toBe("۰۹:۱۵");
    await user.click(screen.getByRole("button", { name: "reset" }));
    expect((screen.getByLabelText("زمان شروع") as HTMLInputElement).value).toBe("");
  });

  it("explains a date that is not a real Jalali date and sends nothing", async () => {
    const user = userEvent.setup();
    render(<DateTimeHarness />);
    await user.type(screen.getByLabelText("زمان شروع"), "1404/12/30"); // 1404 is a common year
    expect(screen.getByText(/تاریخ را شمسی/)).toBeTruthy();
    expect(screen.getByTestId("value").textContent).toBe("");
  });

  it("picks a day from a Jalali month grid", async () => {
    const user = userEvent.setup();
    render(<DateTimeHarness initial="2026-12-14" withTime={false} />);
    await user.click(screen.getByRole("button", { name: "انتخاب از تقویم" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/آذر/)).toBeTruthy();
    expect(within(dialog).getByRole("gridcell", { selected: true }).textContent).toBe("۲۳");
    // Saturday-first week: 1 Azar 1405 (22 Nov 2026) is a Sunday, one blank before it.
    expect(within(dialog).getAllByRole("columnheader")[0]?.textContent).toBe("ش");
    await user.click(within(dialog).getByRole("button", { name: "ماه بعد" }));
    expect(within(dialog).getByText(/دی/)).toBeTruthy();
    await user.click(within(dialog).getByRole("gridcell", { name: "۱" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect((screen.getByLabelText("زمان شروع") as HTMLInputElement).value).toBe("۱۴۰۵/۱۰/۰۱");
    expect(screen.getByTestId("value").textContent).toBe("2026-12-22");
  });

  it("moves through days with the keyboard and closes with Escape", async () => {
    const user = userEvent.setup();
    render(<DateTimeHarness initial="2026-12-14" withTime={false} />);
    await user.click(screen.getByRole("button", { name: "انتخاب از تقویم" }));
    const dialog = screen.getByRole("dialog");
    expect(document.activeElement).toBe(within(dialog).getByRole("gridcell", { name: "۲۳" }));
    fireEvent.keyDown(dialog, { key: "ArrowDown" });
    expect(document.activeElement).toBe(within(dialog).getByRole("gridcell", { name: "۳۰" }));
    fireEvent.keyDown(dialog, { key: "ArrowDown" }); // into Dey
    expect(within(dialog).getByText(/دی/)).toBeTruthy();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "انتخاب از تقویم" }));
  });

  it("keeps Jalali text for date-only fields and passes axe", async () => {
    function Harness() {
      const [v, setV] = useState("");
      return <JalaliDateField id="birth" label="تاریخ تولد" value={v} onChange={setV} />;
    }
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    await user.click(screen.getByRole("button", { name: "انتخاب از تقویم" }));
    await user.click(screen.getByRole("button", { name: "امروز" }));
    expect((screen.getByLabelText("تاریخ تولد") as HTMLInputElement).value).toMatch(/^[۰-۹]{4}\/[۰-۹]{2}\/[۰-۹]{2}$/);
    const result = await axe.run(container);
    expect(result.violations).toEqual([]);
  });

  it("shows dates in the Jalali calendar in English too", () => {
    setPrefs({ locale: "en", theme: "system" });
    expect(formatJalaliDate("2026-12-14T08:00:00Z")).toBe("23 Azar 1405 AP");
    expect(formatGregorianMonthSpan("2026-12")).toBe("10 Azar 1405 AP to 10 Dey 1405 AP");
    setPrefs({ locale: "fa", theme: "system" });
    expect(formatGregorianMonthSpan("2026-12")).toBe("۱۰ آذر ۱۴۰۵ تا ۱۰ دی ۱۴۰۵");
    expect(recentGregorianMonths(3, new Date("2026-01-15T00:00:00Z"))).toEqual(["2026-01", "2025-12", "2025-11"]);
  });
});
