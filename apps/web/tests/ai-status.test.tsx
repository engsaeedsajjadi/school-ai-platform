/** The AI service status shown above the tutor and the assistant comes from /ai/status alone. */
import axe from "axe-core";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { AIServiceStatus } from "@/components/tenant/AIServiceStatus";
import type { AIStatus } from "@/lib/ai";

afterEach(() => cleanup());

const status = (over: Partial<AIStatus> = {}): AIStatus => ({
  enabled: true,
  configured: true,
  providers: [
    { slot: "primary", provider: "local", model: "m1", external: false, usable: true },
    { slot: "fallback", provider: "cloud", model: "m2", external: true, usable: false },
  ],
  tutor_available: true,
  reason: null,
  assistant_available: true,
  streaming: true,
  ...over,
});

describe("AI service status", () => {
  it("shows availability and live answers when the server streams", async () => {
    const { container } = render(<AIServiceStatus status={status()} available />);
    const list = screen.getByRole("list", { name: "وضعیت سرویس هوش مصنوعی" });
    expect(list.textContent).toContain("در دسترس");
    expect(list.textContent).toContain("پاسخ هم‌زمان");
    expect(list.textContent).not.toContain("مدل فعال");
    const result = await axe.run(container);
    expect(result.violations).toEqual([]);
  });

  it("says when the tool is closed and never claims live answers then", () => {
    render(<AIServiceStatus status={status({ tutor_available: false, reason: "consent_required" })} available={false} />);
    const list = screen.getByRole("list", { name: "وضعیت سرویس هوش مصنوعی" });
    expect(list.textContent).toContain("در دسترس نیست");
    expect(list.textContent).not.toContain("پاسخ هم‌زمان");
  });

  it("counts only usable models and flags an external one only when it is usable", () => {
    const { rerender } = render(<AIServiceStatus status={status()} available showProviders />);
    let list = screen.getByRole("list", { name: "وضعیت سرویس هوش مصنوعی" });
    expect(list.textContent).toContain("۱ مدل فعال");
    expect(list.textContent).toContain("فقط سرویس داخلی");
    rerender(
      <AIServiceStatus
        status={status({ providers: [{ slot: "primary", provider: "cloud", model: "m2", external: true, usable: true }] })}
        available
        showProviders
      />,
    );
    list = screen.getByRole("list", { name: "وضعیت سرویس هوش مصنوعی" });
    expect(list.textContent).toContain("سرویس بیرونی");
  });
});
