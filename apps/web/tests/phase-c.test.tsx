import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LoginForm, normalizeCode, validateCode } from "@/components/LoginForm";
import { groupSecret, MfaCard } from "@/components/MfaCard";
import {
  validateMember,
  validateSchool,
  validateSupportGrant,
  assignableSchools,
} from "@/components/tenant/forms";
import {
  ApiError,
  api,
  login,
  setAccessToken,
  type School,
  type User,
} from "@/lib/api";

const challenge = {
  mfa_required: true as const,
  mfa_token: "challenge-token",
  expires_in: 300,
};

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const user: User = {
  id: "u",
  email: "a@b.example.com",
  display_name: "A",
  platform_role: null,
  permissions: [],
  memberships: [],
  mfa_enabled: false,
};

describe("two-step login", () => {
  it("asks for the code after a password that needs MFA, then verifies it", async () => {
    const onSubmit = vi.fn().mockResolvedValue(challenge);
    const onVerifyCode = vi.fn().mockResolvedValue(undefined);
    render(<LoginForm onSubmit={onSubmit} onVerifyCode={onVerifyCode} />);
    await userEvent.type(screen.getByLabelText("ایمیل"), "a@b.example.com");
    await userEvent.type(screen.getByLabelText("رمز عبور"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));

    const code = await screen.findByLabelText("کد تأیید");
    await userEvent.click(screen.getByRole("button", { name: "تأیید و ورود" }));
    expect(onVerifyCode).not.toHaveBeenCalled();
    expect(
      screen.getByText("کد ۶ رقمی برنامه احراز هویت را وارد کنید."),
    ).toBeTruthy();

    // Persian digits from a Persian keyboard are accepted.
    await userEvent.type(code, "۱۲۳ ۴۵۶");
    await userEvent.click(screen.getByRole("button", { name: "تأیید و ورود" }));
    expect(onVerifyCode).toHaveBeenCalledWith(challenge, "123456");
  });

  it("returns to the password step when the challenge expired", async () => {
    const onVerifyCode = vi
      .fn()
      .mockRejectedValue(new ApiError(401, "unauthorized", "x", null));
    render(
      <LoginForm
        onSubmit={vi.fn().mockResolvedValue(challenge)}
        onVerifyCode={onVerifyCode}
      />,
    );
    await userEvent.type(screen.getByLabelText("ایمیل"), "a@b.example.com");
    await userEvent.type(screen.getByLabelText("رمز عبور"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));
    await userEvent.type(await screen.findByLabelText("کد تأیید"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "تأیید و ورود" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "مهلت مرحله دوم تمام شد",
    );
    expect(screen.getByLabelText("رمز عبور")).toBeTruthy();
  });

  it("keeps the code step and shows the error for a wrong code", async () => {
    const onVerifyCode = vi
      .fn()
      .mockRejectedValue(new ApiError(401, "invalid_code", "x", null));
    render(
      <LoginForm
        onSubmit={vi.fn().mockResolvedValue(challenge)}
        onVerifyCode={onVerifyCode}
      />,
    );
    await userEvent.type(screen.getByLabelText("ایمیل"), "a@b.example.com");
    await userEvent.type(screen.getByLabelText("رمز عبور"), "pw");
    await userEvent.click(screen.getByRole("button", { name: "ورود" }));
    await userEvent.type(await screen.findByLabelText("کد تأیید"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "تأیید و ورود" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "کد تأیید درست نیست",
    );
    expect(screen.getByLabelText("کد تأیید")).toBeTruthy();
  });

  it("code helpers", () => {
    expect(normalizeCode("٠١٢ ۳۴۵")).toBe("012345");
    expect(validateCode("12345")).toBeDefined();
    expect(validateCode("123456")).toBeUndefined();
  });
});

describe("api client MFA branch", () => {
  beforeEach(() => setAccessToken(null));

  it("does not store a token when login returns a challenge", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(200, challenge))
      .mockResolvedValueOnce(json(200, {}));
    vi.stubGlobal("fetch", fetchMock);
    const res = await login("a@b.example.com", "pw");
    expect(res).toEqual(challenge);
    await api.me().catch(() => null);
    expect(
      (fetchMock.mock.calls[1]![1].headers as Headers).get("Authorization"),
    ).toBeNull();
  });

  it("encodes tenant ids in paths", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(200, []));
    vi.stubGlobal("fetch", fetchMock);
    await api.listSchools("../platform");
    expect(fetchMock.mock.calls[0]![0]).toBe(
      "/api/v1/tenants/..%2Fplatform/schools",
    );
  });
});

describe("MFA card", () => {
  it("enrols: shows the key, then enables with the code", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        json(200, {
          secret: "ABCDEFGHIJKLMNOP",
          otpauth_uri: "otpauth://totp/x?secret=ABCD",
        }),
      )
      .mockResolvedValueOnce(json(200, { ...user, mfa_enabled: true }));
    vi.stubGlobal("fetch", fetchMock);
    const onUserChange = vi.fn();
    render(<MfaCard user={user} onUserChange={onUserChange} />);
    await userEvent.click(screen.getByRole("button", { name: "فعال‌سازی" }));
    expect(await screen.findByText("ABCD EFGH IJKL MNOP")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("کد تأیید"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "تأیید" }));
    // The password is required before anything is sent.
    expect(await screen.findByText("رمز عبور فعلی را وارد کنید.")).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await userEvent.type(
      screen.getByLabelText("رمز عبور فعلی"),
      "current-password",
    );
    await userEvent.click(screen.getByRole("button", { name: "تأیید" }));
    expect(await screen.findByText("ورود دومرحله‌ای فعال شد.")).toBeTruthy();
    expect(JSON.parse(fetchMock.mock.calls[1]![1].body)).toEqual({
      code: "123456",
      password: "current-password",
    });
    expect(onUserChange).toHaveBeenCalledWith(
      expect.objectContaining({ mfa_enabled: true }),
    );
  });

  it("has no detectable accessibility violations", async () => {
    const { container } = render(
      <MfaCard user={user} onUserChange={vi.fn()} />,
    );
    const results = await axe.run(container, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("groups secrets", () => {
    expect(groupSecret("ABCDEFGHI")).toBe("ABCD EFGH I");
  });
});

describe("assignable schools", () => {
  const schools = [
    { id: "s1", name: "الف" },
    { id: "s2", name: "ب" },
  ] as School[];

  it("tenant-wide scope offers every school, even with a school membership", () => {
    expect(
      assignableSchools({ member_school_ids: null }, schools).map((s) => s.id),
    ).toEqual(["s1", "s2"]);
  });

  it("school scope offers only those schools; no scope offers none", () => {
    expect(
      assignableSchools({ member_school_ids: ["s2"] }, schools).map(
        (s) => s.id,
      ),
    ).toEqual(["s2"]);
    expect(assignableSchools({ member_school_ids: [] }, schools)).toEqual([]);
  });
});

describe("tenant forms validation", () => {
  it("school", () => {
    expect(
      validateSchool({
        name: "دبیرستان البرز",
        code: "alborz",
        timezone: "Asia/Tehran",
      }),
    ).toEqual({});
    expect(
      Object.keys(
        validateSchool({ name: "a", code: "Bad Code", timezone: "" }),
      ).sort(),
    ).toEqual(["code", "name", "timezone"]);
  });

  it("member: school-scoped roles need a school, org admins must not have one", () => {
    const base = {
      email: "t@b.example.com",
      display_name: "معلم",
      role: "teacher",
      school_id: null,
      initial_password: null,
    };
    expect(validateMember(base).school_id).toBeDefined();
    expect(validateMember({ ...base, school_id: "s1" })).toEqual({});
    expect(
      validateMember({ ...base, role: "organization_admin", school_id: "s1" })
        .school_id,
    ).toBeDefined();
    expect(validateMember({ ...base, role: "parent_guardian" })).toEqual({});
    expect(
      validateMember({ ...base, school_id: "s1", initial_password: "short" })
        .initial_password,
    ).toBeDefined();
  });

  it("support grant", () => {
    const ok = {
      support_user_email: "s@b.example.com",
      reason: "بررسی مشکل ورود",
      duration_hours: 4,
    };
    expect(validateSupportGrant(ok)).toEqual({});
    expect(
      validateSupportGrant({ ...ok, duration_hours: 0 }).duration_hours,
    ).toBeDefined();
    expect(
      validateSupportGrant({ ...ok, duration_hours: 73 }).duration_hours,
    ).toBeDefined();
    expect(
      validateSupportGrant({ ...ok, reason: "کوتاه" }).reason,
    ).toBeDefined();
  });
});

describe("people picker", () => {
  it("asks the API for one role, searches server-side and refetches when members change", async () => {
    const { PersonPicker } = await import("@/components/tenant/PersonPicker");
    const member = (id: string, name: string, status = "active") => ({
      membership_id: `m-${id}`,
      user_id: id,
      email: `${id}@x.example.com`,
      display_name: name,
      role: "student",
      school_id: "s1",
      status,
    });
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = new URL(String(input), "http://localhost");
        const items = url.searchParams.get("q")
          ? [member("u9", "دانش‌آموز نهم")]
          : [member("u1", "دانش‌آموز یک"), member("u2", "معلق", "suspended")];
        return json(200, {
          items,
          total: url.searchParams.get("q") ? 1 : 120,
          limit: 50,
          offset: 0,
        });
      });
    const onChange = vi.fn();
    const { rerender } = render(
      <PersonPicker
        id="p"
        label="دانش‌آموز"
        tenantId="t1"
        role="student"
        value=""
        onChange={onChange}
      />,
    );
    const select = await screen.findByRole("combobox", { name: "دانش‌آموز" });
    await screen.findByRole("option", { name: /دانش‌آموز یک/ });
    expect(screen.queryByRole("option", { name: /معلق/ })).toBeNull(); // suspended people are not offered
    expect(screen.getByText(/برای یافتن بقیه/)).toBeTruthy(); // 120 > 50: tell the user to search
    const first = new URL(String(spy.mock.calls[0]![0]), "http://localhost");
    expect(first.pathname).toBe("/api/v1/tenants/t1/members");
    expect(first.searchParams.get("role")).toBe("student");

    await userEvent.type(screen.getByLabelText("جست‌وجوی دانش‌آموز"), "نهم");
    await screen.findByRole("option", { name: /دانش‌آموز نهم/ });
    const last = new URL(String(spy.mock.calls.at(-1)![0]), "http://localhost");
    expect(last.searchParams.get("q")).toBe("نهم");
    await userEvent.selectOptions(select, "u9");
    expect(onChange).toHaveBeenCalledWith("u9");

    const calls = spy.mock.calls.length;
    rerender(
      <PersonPicker
        id="p"
        label="دانش‌آموز"
        tenantId="t1"
        role="student"
        value=""
        onChange={onChange}
        version={1}
      />,
    );
    await vi.waitFor(() =>
      expect(spy.mock.calls.length).toBeGreaterThan(calls),
    );
    spy.mockRestore();
  });
});
