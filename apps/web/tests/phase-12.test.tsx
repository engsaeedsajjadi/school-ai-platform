import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BillingPanel } from "@/components/billing/BillingPanel";
import { AuthProvider } from "@/components/AuthProvider";
import { PreferencesProvider } from "@/components/PreferencesProvider";
import { planPayload } from "@/components/platform/PlansAdmin";
import { paidAt } from "@/components/platform/TenantsBillingAdmin";
import { FeedbackPage, LeadPage, validateLead } from "@/components/site/Forms";
import { PlanCards } from "@/components/site/Pricing";
import { formatMoney, fromMinor, LIMIT_KEYS, toMinor, type Invoice, type Overview, type Plan, type PublicPlan } from "@/lib/billing";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
type Call = { url: string; method: string; body: unknown };
function mockFetch(handler: (url: string, method: string, body: unknown) => Response | undefined): Call[] {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return handler(url, method, body) ?? json(200, []);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

// The public pages sit inside the app's sign-in check, which finds nobody signed in.
const signedOut = (url: string) => (url.includes("/auth/") ? json(401, { error: { code: "unauthorized", message: "", correlation_id: "a" } }) : undefined);

const basic: PublicPlan = {
  code: "basic",
  name: "Basic",
  name_fa: "پایه",
  description: "",
  description_fa: "برای مدرسه‌های کوچک",
  price_minor: 25_000_000,
  currency: "IRR",
  interval: "month",
  trial_days: 14,
  limits: { students: 300, teachers: 30, ai_tokens_monthly: null },
  features: ["parent_portal", "ai_assistant"],
  contact_sales: false,
};
const pro: PublicPlan = { ...basic, code: "pro", name: "Professional", name_fa: "حرفه‌ای", price_minor: 60_000_000, limits: { students: 1000 }, features: ["live_classroom", "parent_portal", "ai_assistant"] };
const enterprise: PublicPlan = { ...basic, code: "enterprise", name: "Enterprise", name_fa: "سازمانی", price_minor: 0, contact_sales: true, limits: {} };

describe("money", () => {
  it("reads amounts in the currency's smallest unit, Persian digits included", () => {
    expect(toMinor("1,500,000", "IRR")).toBe(1_500_000);
    expect(toMinor("۲۵۰۰۰۰۰", "IRR")).toBe(2_500_000);
    expect(toMinor("12.5", "USD")).toBe(1250);
    expect(toMinor("12٫05", "USD")).toBe(1205);
    expect(toMinor("0", "USD")).toBe(0);
  });

  it("refuses what is not an amount", () => {
    expect(toMinor("12.555", "USD")).toBeNaN();
    expect(toMinor("-5", "USD")).toBeNaN();
    expect(toMinor("abc", "IRR")).toBeNaN();
    expect(toMinor("", "IRR")).toBeNaN();
    expect(toMinor("1.5", "IRR")).toBeNaN();
  });

  it("round-trips a stored price and formats it", () => {
    expect(fromMinor(1250, "USD")).toBe("12.50");
    expect(fromMinor(1_500_000, "IRR")).toBe("1500000");
    expect(formatMoney(1250, "USD")).toMatch(/۱۲٫۵۰/);
    expect(formatMoney(25_000_000, "IRR")).toMatch(/۲۵٬۰۰۰٬۰۰۰/);
  });
});

const form = {
  code: "school-plus",
  name: "School plus",
  name_fa: "مدرسه پلاس",
  description: "",
  description_fa: "",
  price: "40,000,000",
  currency: "irr",
  interval: "month" as const,
  trial_days: "7",
  limits: { ...Object.fromEntries(LIMIT_KEYS.map((k) => [k, ""])), students: "500", schools: "2" },
  features: ["parent_portal" as const],
  public: true,
  active: true,
  contact_sales: false,
  sort_order: "3",
};

describe("plan form", () => {
  it("builds the API body; a blank limit means unlimited", () => {
    const r = planPayload(form as never);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.body.currency).toBe("IRR");
    expect(r.body.price_minor).toBe(40_000_000);
    expect(r.body.trial_days).toBe(7);
    expect(r.body.limits.students).toBe(500);
    expect(r.body.limits.teachers).toBeNull();
    expect(r.body.features).toEqual(["parent_portal"]);
  });

  it("names every wrong field", () => {
    const r = planPayload({ ...form, code: "Bad Code", currency: "rial", trial_days: "400", limits: { ...form.limits, students: "-1" } } as never);
    expect(r.ok).toBe(false);
    if (r.ok) return;
    expect(Object.keys(r.errors).sort()).toEqual(["code", "currency", "limit_students", "price", "trial_days"].sort());
  });
});

describe("bank transfer date", () => {
  it("keeps an earlier day at noon UTC and never sends a time in the future", () => {
    const now = new Date("2026-12-12T08:00:00Z");
    expect(paidAt("2026-12-10", now)).toBe("2026-12-10T12:00:00.000Z");
    expect(paidAt("2026-12-12", now)).toBe("2026-12-12T08:00:00.000Z");
  });
});

describe("pricing", () => {
  it("shows each plan with its price, limits and the right call to action", async () => {
    const { container } = render(<PlanCards plans={[basic, pro, enterprise]} />);
    const card = (name: string) => screen.getByRole("heading", { name }).closest("li") as HTMLElement;
    expect(within(card("پایه")).getByRole("link", { name: "شروع با این پلن" }).getAttribute("href")).toBe("/signup?plan=basic");
    expect(within(card("سازمانی")).getByRole("link", { name: "تماس با فروش" }).getAttribute("href")).toBe("/demo");
    expect(within(card("پایه")).getByText(/۳۰۰/)).toBeTruthy();
    expect(within(card("پایه")).getByText(/روز آزمایش رایگان/)).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("lead forms", () => {
  const filled = {
    organization_name: "دبستان نمونه",
    contact_name: "سارا احمدی",
    email: "sara@example.com",
    phone: "۰۹۱۲ ۱۲۳ ۴۵۶۷",
    role: "",
    student_count: "۲۵۰",
    city: "",
    message: "",
    plan_code: "basic",
    desired_slug: "nemoone",
    website: "",
    consent: true,
  };

  it("checks the form before sending and converts digits", () => {
    const ok = validateLead("signup", filled);
    expect(ok.body).toMatchObject({ kind: "signup", student_count: 250, phone: "0912 123 4567", plan_code: "basic", desired_slug: "nemoone", consent: true });
    const demo = validateLead("demo", filled);
    expect(demo.body).toMatchObject({ kind: "demo", plan_code: null, desired_slug: null });
    const bad = validateLead("signup", { ...filled, email: "nope", consent: false, desired_slug: "-x" });
    expect(bad.body).toBeNull();
    expect(Object.keys(bad.errors).sort()).toEqual(["consent", "desired_slug", "email"]);
  });

  it("sends a signup with the chosen plan and the hidden field left empty", async () => {
    const calls = mockFetch((url, method) => {
      if (signedOut(url)) return signedOut(url);
      if (url.endsWith("/public/plans")) return json(200, [basic, pro, enterprise]);
      if (url.endsWith("/public/leads") && method === "POST") return json(202, { received: true });
      return undefined;
    });
    const user = userEvent.setup();
    const { container } = render(
      <AuthProvider>
        <PreferencesProvider>
          <LeadPage kind="signup" initialPlan="pro" />
        </PreferencesProvider>
      </AuthProvider>,
    );
    await screen.findByRole("option", { name: "حرفه‌ای" });
    expect(screen.queryByRole("option", { name: "سازمانی" })).toBeNull();
    expect((screen.getByLabelText("پلن") as HTMLSelectElement).value).toBe("pro");

    await user.click(screen.getByRole("button", { name: "ارسال درخواست ثبت‌نام" }));
    expect(screen.getByText("برای ارسال، موافقت با تماس لازم است.")).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/public/leads"))).toBe(false);

    await user.type(screen.getByLabelText("نام مدرسه یا سازمان"), "دبیرستان البرز");
    await user.type(screen.getByLabelText("نام و نام خانوادگی"), "علی رضایی");
    await user.type(screen.getByLabelText("ایمیل"), "ali@example.com");
    await user.click(screen.getByLabelText(/موافقم/));
    await user.click(screen.getByRole("button", { name: "ارسال درخواست ثبت‌نام" }));
    expect(await screen.findByText(/درخواست شما ثبت شد/)).toBeTruthy();
    const sent = calls.find((c) => c.url.endsWith("/public/leads"));
    expect(sent?.body).toMatchObject({ kind: "signup", organization_name: "دبیرستان البرز", email: "ali@example.com", plan_code: "pro", website: null, consent: true });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("shows the API's message when sending fails", async () => {
    mockFetch((url) => {
      if (signedOut(url)) return signedOut(url);
      if (url.endsWith("/public/feedback")) return json(429, { error: { code: "rate_limited", message: "Too many", correlation_id: "c1" } });
      return undefined;
    });
    const user = userEvent.setup();
    render(
      <AuthProvider>
        <PreferencesProvider>
          <FeedbackPage />
        </PreferencesProvider>
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("پیام"), "صفحه کارنامه کند است");
    await user.click(screen.getByRole("button", { name: "ارسال بازخورد" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText(/سپاس/)).toBeNull();
  });
});

const plan: Plan = { ...basic, id: "p1", public: true, active: true, sort_order: 1 };
const invoice = (extra: Partial<Invoice> = {}): Invoice => ({
  id: "i1",
  tenant_id: "t1",
  number: "INV-2026-000007",
  kind: "subscription",
  status: "open",
  currency: "IRR",
  subtotal_minor: 25_000_000,
  tax_minor: 0,
  total_minor: 25_000_000,
  amount_paid_minor: 0,
  amount_refunded_minor: 0,
  lines: [],
  period_start: "2026-12-01T00:00:00Z",
  period_end: "2027-01-01T00:00:00Z",
  due_at: "2026-12-15T00:00:00Z",
  paid_at: null,
  voided_at: null,
  created_at: "2026-12-01T00:00:00Z",
  ...extra,
});
const overview = (extra: Partial<Overview> = {}): Overview => ({
  mode: "saas",
  plan,
  pending_plan: null,
  subscription: {
    id: "s1",
    tenant_id: "t1",
    plan_id: "p1",
    status: "active",
    current_period_start: "2026-12-01T00:00:00Z",
    current_period_end: "2027-01-01T00:00:00Z",
    trial_ends_at: null,
    pending_plan_id: null,
    cancel_at_period_end: false,
    canceled_at: null,
    past_due_since: null,
  },
  writable: true,
  usage: [
    { key: "students", label: "students", used: 290, limit: 300 },
    { key: "teachers", label: "teachers", used: 4, limit: 30 },
  ],
  open_invoices: [invoice()],
  providers: ["zarinpal"],
  bank_transfer: true,
  seller_name: "School AI",
  support_email: "billing@example.com",
  ...extra,
});

function billingApi(permissions: string[], ov: Overview, extra?: (url: string, method: string, body: unknown) => Response | undefined) {
  return mockFetch((url, method, body) => {
    const own = extra?.(url, method, body);
    if (own) return own;
    if (url.endsWith("/tenants/t1/access")) return json(200, { tenant: { id: "t1", name: "مدرسه", slug: "t1" }, roles: [], permissions, school_ids: [], region_ids: [], member_school_ids: null, via_support_grant: false });
    if (url.endsWith("/tenants/t1/billing")) return json(200, ov);
    if (url.endsWith("/public/plans")) return json(200, [basic, pro, enterprise]);
    if (url.includes("/billing/invoices?")) return json(200, { items: ov.open_invoices, total: ov.open_invoices.length, limit: 20, offset: 0 });
    if (url.includes("/billing/payments?")) return json(200, { items: [], total: 0, limit: 20, offset: 0 });
    return undefined;
  });
}

describe("organization billing page", () => {
  it("shows the plan, usage near the limit and open invoices to a reader, without actions", async () => {
    billingApi(["tenant.billing.read"], overview());
    const { container } = render(<BillingPanel tenantId="t1" payment={null} invoiceId={null} />);
    expect(await screen.findAllByText("INV-2026-000007")).not.toHaveLength(0);
    expect(screen.getAllByText("پایه").length).toBeGreaterThan(0);
    expect(screen.getByText(/۲۹۰/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /پرداخت/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /لغو در پایان دوره/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /این پلن/ })).toBeNull();
    await waitFor(async () => expect((await axe.run(container)).violations).toEqual([]));
  });

  it("starts an online payment and follows only an https gateway address", async () => {
    const assign = vi.fn();
    const calls = billingApi(["tenant.billing.read", "tenant.billing.manage"], overview(), (url, method) => {
      if (url.endsWith("/billing/invoices/i1/checkout") && method === "POST") return json(201, { payment_id: "pay1", redirect_url: "https://payment.zarinpal.com/pg/StartPay/A0001" });
      return undefined;
    });
    const user = userEvent.setup();
    render(<BillingPanel tenantId="t1" payment={null} invoiceId={null} navigate={assign} />);
    const pay = await screen.findByRole("button", { name: /زرین‌پال/ });
    await user.click(pay);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://payment.zarinpal.com/pg/StartPay/A0001"));
    expect(calls.find((c) => c.url.endsWith("/checkout"))?.body).toEqual({ provider: "zarinpal" });
    // Bank transfer has no checkout: its instructions name the support address instead.
    expect(screen.queryByRole("button", { name: /انتقال بانکی/ })).toBeNull();
    expect(screen.getByText(/billing@example.com/)).toBeTruthy();
  });

  it("refuses a gateway address that is not https", async () => {
    const assign = vi.fn();
    billingApi(["tenant.billing.read", "tenant.billing.manage"], overview(), (url, method) => {
      if (url.endsWith("/checkout") && method === "POST") return json(201, { payment_id: "pay1", redirect_url: "javascript:alert(1)" });
      return undefined;
    });
    const user = userEvent.setup();
    render(<BillingPanel tenantId="t1" payment={null} invoiceId={null} navigate={assign} />);
    await user.click(await screen.findByRole("button", { name: /زرین‌پال/ }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(assign).not.toHaveBeenCalled();
  });

  it("explains a plan limit the API reports when switching plans", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    billingApi(["tenant.billing.read", "tenant.billing.manage"], overview(), (url, method) => {
      if (url.endsWith("/billing/subscription/change") && method === "POST")
        return json(409, { error: { code: "usage_exceeds_plan", message: "Usage exceeds plan", correlation_id: "c2", details: { key: "students" } } });
      return undefined;
    });
    const user = userEvent.setup();
    render(<BillingPanel tenantId="t1" payment={null} invoiceId={null} />);
    const proName = await screen.findByText("حرفه‌ای");
    await user.click(within(proName.closest("li") as HTMLElement).getByRole("button", { name: "تغییر به این پلن" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("tells the payer what happened after the gateway sends them back", async () => {
    billingApi(["tenant.billing.read"], overview({ open_invoices: [] }));
    render(<BillingPanel tenantId="t1" payment="canceled" invoiceId="i1" />);
    expect(await screen.findByText(/پرداخت را لغو کردید/)).toBeTruthy();
  });

  it("says when billing is off for this installation", async () => {
    billingApi(["tenant.billing.read"], overview({ mode: "off", plan: null, subscription: null, open_invoices: [], usage: [] }));
    render(<BillingPanel tenantId="t1" payment={null} invoiceId={null} />);
    expect(await screen.findByText(/بدون پلن و پرداخت/)).toBeTruthy();
  });
});
