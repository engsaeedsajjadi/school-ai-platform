import type { Locator } from "@playwright/test";

/**
 * Forms take dates in the Jalali calendar (D-111): a date box ("1405/09/23") and a time box
 * ("08:30") whose id is the date box's id plus "-time". `local` is a datetime-local value
 * ("2026-12-14T08:30", the browser's time zone).
 */
export async function fillJalaliDateTime(scope: Locator, label: string, local: string): Promise<void> {
  const [isoDate = "", clock = ""] = local.split("T");
  const parts = new Intl.DateTimeFormat("en-US-u-ca-persian-nu-latn", {
    timeZone: "UTC",
    year: "numeric",
    month: "numeric",
    day: "numeric",
  }).formatToParts(new Date(`${isoDate}T00:00:00Z`));
  const get = (t: string) => String(parts.find((p) => p.type === t)?.value ?? "").padStart(2, "0");
  const dateBox = scope.getByLabel(label);
  await dateBox.fill(`${get("year")}/${get("month")}/${get("day")}`);
  const id = await dateBox.getAttribute("id");
  await scope.locator(`[id="${id}-time"]`).fill(clock.slice(0, 5));
}
