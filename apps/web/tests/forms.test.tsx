import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";

import { LoginForm, validateLogin } from "@/components/LoginForm";
import { validateBootstrap } from "@/components/TenantAdmin";
import { ApiError } from "@/lib/api";

describe("LoginForm", () => {
  it("validates in Persian before calling the API", async () => {
    const onSubmit = vi.fn();
    render(<LoginForm onSubmit={onSubmit} onVerifyCode={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("ایمیل را وارد کنید.")).toBeTruthy();
    expect(screen.getByLabelText("ایمیل").getAttribute("aria-invalid")).toBe(
      "true",
    );
  });

  it("submits trimmed credentials", async () => {
    const onSubmit = vi.fn().mockResolvedValue(null);
    render(<LoginForm onSubmit={onSubmit} onVerifyCode={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("ایمیل"), "  a@b.example.com ");
    await userEvent.type(screen.getByLabelText("رمز عبور"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));
    expect(onSubmit).toHaveBeenCalledWith("a@b.example.com", "pw");
  });

  it("shows the server error, its reference, and clears the password", async () => {
    const onSubmit = vi
      .fn()
      .mockRejectedValue(new ApiError(429, "too_many_attempts", "x", "cid-9"));
    render(<LoginForm onSubmit={onSubmit} onVerifyCode={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("ایمیل"), "a@b.example.com");
    await userEvent.type(screen.getByLabelText("رمز عبور"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "تلاش‌های ناموفق زیاد بود",
    );
    expect(screen.getByText(/cid-9/)).toBeTruthy();
    expect((screen.getByLabelText("رمز عبور") as HTMLInputElement).value).toBe(
      "",
    );
  });

  it("has no detectable accessibility violations", async () => {
    const { container } = render(
      <LoginForm onSubmit={vi.fn()} onVerifyCode={vi.fn()} />,
    );
    const results = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("pure validator", () => {
    expect(validateLogin("bad", "")).toEqual({
      email: "قالب ایمیل درست نیست.",
      password: "رمز عبور را وارد کنید.",
    });
    expect(validateLogin("a@b.example.com", "x")).toEqual({});
  });
});

describe("tenant bootstrap validation", () => {
  const ok = {
    organization_name: "سازمان",
    tenant_name: "مدرسه",
    tenant_slug: "alborz-high",
    owner_email: "o@b.example.com",
    owner_display_name: "مالک",
    owner_initial_password: "",
  };

  it("accepts valid input with an empty password (existing user)", () => {
    expect(validateBootstrap(ok)).toEqual({});
  });

  it("mirrors the server rules", () => {
    const e = validateBootstrap({
      ...ok,
      tenant_slug: "Bad Slug",
      owner_initial_password: "short",
    });
    expect(Object.keys(e).sort()).toEqual([
      "owner_initial_password",
      "tenant_slug",
    ]);
  });
});
