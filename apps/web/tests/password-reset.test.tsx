import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ForgotPasswordForm, ResetPasswordForm, validateNewPassword } from "@/components/PasswordReset";

// REM-014: ask for a reset link, then set a new password with it.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
type Seen = { path: string; body: unknown; auth: string | null };
function api(answer: (path: string) => Response): Seen[] {
  const seen: Seen[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input), "http://localhost").pathname;
    seen.push({ path, body: init?.body ? JSON.parse(String(init.body)) : null, auth: new Headers(init?.headers).get("Authorization") });
    return answer(path);
  });
  return seen;
}

afterEach(() => vi.restoreAllMocks());

describe("forgot password", () => {
  it("checks the address, then gives the same neutral answer", async () => {
    const seen = api(() => json(202, { status: "sent_if_registered", expires_in_minutes: 30 }));
    const { container } = render(<ForgotPasswordForm />);
    await userEvent.click(screen.getByRole("button", { name: "فرستادن پیوند بازیابی" }));
    expect(screen.getByText("ایمیل را وارد کنید.")).toBeTruthy();
    expect(seen).toEqual([]);
    await userEvent.type(screen.getByLabelText("ایمیل حساب"), "sara@example.com");
    await userEvent.click(screen.getByRole("button", { name: "فرستادن پیوند بازیابی" }));
    expect(await screen.findByText(/اگر این ایمیل در سامانه ثبت شده باشد/)).toBeTruthy();
    expect(screen.getByText(/۳۰ دقیقه/)).toBeTruthy();
    expect(seen).toEqual([{ path: "/api/v1/auth/password-reset", body: { email: "sara@example.com" }, auth: null }]);
    const result = await axe.run(container);
    expect(result.violations).toEqual([]);
  });

  it("says so when the server has no e-mail set up", async () => {
    api(() => json(503, { error: { code: "password_reset_unavailable", message: "x" } }));
    render(<ForgotPasswordForm />);
    await userEvent.type(screen.getByLabelText("ایمیل حساب"), "sara@example.com");
    await userEvent.click(screen.getByRole("button", { name: "فرستادن پیوند بازیابی" }));
    expect(await screen.findByText(/راه‌اندازی نشده است/)).toBeTruthy();
  });
});

describe("reset password", () => {
  it("validates, sends the token and tells about the second factor", async () => {
    expect(validateNewPassword("short", "short").next).toBeTruthy();
    expect(validateNewPassword("long-enough-pass", "other").again).toBeTruthy();
    const seen = api(() => json(200, { status: "password_set", mfa_required: true }));
    const { container } = render(<ResetPasswordForm token="tok_abcdefghijklmnopqrstuvwxyz" />);
    await userEvent.type(screen.getByLabelText("رمز تازه"), "a-brand-new-password");
    await userEvent.type(screen.getByLabelText("تکرار رمز"), "a-brand-new-password");
    expect((await axe.run(container)).violations).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "ثبت رمز تازه" }));
    expect(await screen.findByText(/کد برنامه احراز هویت هم لازم است/)).toBeTruthy();
    expect(seen[0]).toEqual({
      path: "/api/v1/auth/password-reset/confirm",
      body: { token: "tok_abcdefghijklmnopqrstuvwxyz", new_password: "a-brand-new-password" },
      auth: null,
    });
    expect(screen.getByRole("link", { name: "ورود با رمز تازه" }).getAttribute("href")).toBe("/login");
  });

  it("offers a new link when the link was used or expired", async () => {
    api(() => json(400, { error: { code: "reset_link_invalid", message: "x" } }));
    render(<ResetPasswordForm token="tok_abcdefghijklmnopqrstuvwxyz" />);
    await userEvent.type(screen.getByLabelText("رمز تازه"), "a-brand-new-password");
    await userEvent.type(screen.getByLabelText("تکرار رمز"), "a-brand-new-password");
    await userEvent.click(screen.getByRole("button", { name: "ثبت رمز تازه" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "درخواست پیوند تازه" }).getAttribute("href")).toBe("/forgot-password"));
  });

  it("explains a missing token without asking for a password", () => {
    render(<ResetPasswordForm token={null} />);
    expect(screen.queryByLabelText("رمز تازه")).toBeNull();
    expect(screen.getByRole("link", { name: "درخواست پیوند تازه" })).toBeTruthy();
  });
});
