// Client for phase 12 (ADR-0024): an organization's plan, usage, invoices and payments; the
// super admin's plans, settings, tenants, payments, reports and leads; and the public site's
// plans, demo/signup requests and feedback. Prices and limits always come from the API.

import { request } from "./api";
import { activeLocale } from "./i18n";

export type LimitKey =
  | "students"
  | "teachers"
  | "schools"
  | "classrooms"
  | "exams"
  | "storage_mb"
  | "ai_tokens_monthly"
  | "live_sessions_monthly"
  | "data_retention_days";
export const LIMIT_KEYS: LimitKey[] = [
  "students",
  "teachers",
  "schools",
  "classrooms",
  "exams",
  "storage_mb",
  "ai_tokens_monthly",
  "live_sessions_monthly",
  "data_retention_days",
];
export type FeatureKey = "live_classroom" | "live_recording" | "ai_assistant" | "advanced_reports" | "parent_portal";
export const FEATURE_KEYS: FeatureKey[] = ["live_classroom", "live_recording", "ai_assistant", "advanced_reports", "parent_portal"];

export type Limits = Partial<Record<LimitKey, number | null>>;

export type Plan = {
  id: string;
  code: string;
  name: string;
  name_fa: string;
  description: string;
  description_fa: string;
  price_minor: number;
  currency: string;
  interval: "month" | "year";
  trial_days: number;
  limits: Limits;
  features: FeatureKey[];
  public: boolean;
  active: boolean;
  contact_sales: boolean;
  sort_order: number;
};
export type PlanInput = Omit<Plan, "id">;
export type PublicPlan = Omit<Plan, "id" | "public" | "active" | "sort_order">;

export type SubscriptionStatus = "trialing" | "active" | "past_due" | "suspended" | "canceled";
export type Subscription = {
  id: string;
  tenant_id: string;
  plan_id: string;
  status: SubscriptionStatus;
  current_period_start: string;
  current_period_end: string;
  trial_ends_at: string | null;
  pending_plan_id: string | null;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
  past_due_since: string | null;
};

export type InvoiceLine = { description?: string; amount_minor?: number; kind?: string };
export type InvoiceStatus = "open" | "paid" | "void";
export type Invoice = {
  id: string;
  tenant_id: string;
  number: string;
  kind: string;
  status: InvoiceStatus;
  currency: string;
  subtotal_minor: number;
  tax_minor: number;
  total_minor: number;
  amount_paid_minor: number;
  amount_refunded_minor: number;
  lines: InvoiceLine[];
  period_start: string | null;
  period_end: string | null;
  due_at: string;
  paid_at: string | null;
  voided_at: string | null;
  created_at: string;
};
export type PaymentStatus = "pending" | "succeeded" | "failed" | "canceled";
export type Payment = {
  id: string;
  tenant_id: string;
  invoice_id: string;
  provider: "stripe" | "zarinpal" | "manual";
  status: PaymentStatus;
  amount_minor: number;
  currency: string;
  refunded_minor: number;
  failure_code: string | null;
  completed_at: string | null;
  created_at: string;
};
export type Page<T> = { items: T[]; total: number; limit: number; offset: number };

export type UsageLine = { key: LimitKey; label: string; used: number | null; limit: number | null };
export type Overview = {
  mode: "off" | "saas";
  plan: Plan | null;
  pending_plan: Plan | null;
  subscription: Subscription | null;
  writable: boolean;
  usage: UsageLine[];
  open_invoices: Invoice[];
  providers: string[];
  bank_transfer: boolean;
  seller_name: string;
  support_email: string;
};
export type PlanChange = { subscription: Subscription; effective: "now" | "period_end"; invoice: Invoice | null };
export type Checkout = { payment_id: string; redirect_url: string };

export type TenantRow = {
  tenant_id: string;
  tenant_name: string;
  tenant_slug: string;
  tenant_status: "active" | "suspended";
  plan_code: string | null;
  subscription_status: SubscriptionStatus | null;
  current_period_end: string | null;
  open_due_minor: number;
  currency: string | null;
  created_at: string;
};
export type TenantDetail = {
  row: TenantRow;
  subscription: Subscription | null;
  plan: Plan | null;
  usage: UsageLine[];
  invoices: Invoice[];
  payments: Payment[];
};
export type Settings = { values: Record<string, unknown>; descriptions: Record<string, string>; configured_providers: string[] };
export type CostCategory = "hosting" | "storage" | "ai" | "live" | "sms" | "email" | "other";
export const COST_CATEGORIES: CostCategory[] = ["hosting", "storage", "ai", "live", "sms", "email", "other"];
export type Cost = { id: string; month: string; category: CostCategory; amount_minor: number; currency: string; note: string };

type Row = Record<string, unknown>;
export type Report = {
  start: string;
  end: string;
  mrr: Record<string, number>;
  arr: Record<string, number>;
  revenue_by_month: Row[];
  revenue_by_year: Row[];
  revenue_by_tenant: Row[];
  costs_by_month: Row[];
  subscriptions_by_status: Record<string, number>;
  subscriptions_by_plan: Row[];
  trial_conversion: Row;
  renewal: Row;
  churn: Row;
  leads: Row;
  usage_by_tenant: Row[];
  open_debt: Record<string, number>;
};
export type ServiceStatus = { name: string; ok: boolean; detail: string };
export type PlatformStatus = { services: ServiceStatus[]; billing_mode: string; failed_jobs_24h: number; client_errors_note: string };

export type LeadKind = "demo" | "signup";
export type LeadStatus = "new" | "contacted" | "approved" | "rejected";
export type Lead = {
  id: string;
  kind: LeadKind;
  status: LeadStatus;
  organization_name: string;
  contact_name: string;
  email: string;
  phone: string | null;
  role: string | null;
  student_count: number | null;
  city: string | null;
  message: string;
  plan_code: string | null;
  desired_slug: string | null;
  provisioned_tenant: string | null;
  handled_at: string | null;
  admin_note: string;
  created_at: string;
};
export type LeadInput = {
  kind: LeadKind;
  organization_name: string;
  contact_name: string;
  email: string;
  phone?: string | null;
  role?: string | null;
  student_count?: number | null;
  city?: string | null;
  message?: string;
  plan_code?: string | null;
  desired_slug?: string | null;
  website?: string | null;
  consent: boolean;
};
export type LeadApprove = { tenant_name: string; tenant_slug: string; plan_code: string; owner_initial_password?: string | null; admin_note?: string };
export type LeadApproved = { lead: Lead; tenant_id: string; owner_user_id: string; owner_created: boolean };

export type FeedbackCategory = "idea" | "problem" | "praise" | "other";
export type Feedback = {
  id: string;
  source: string;
  category: FeedbackCategory;
  rating: number | null;
  message: string;
  page: string | null;
  email: string | null;
  resolved: boolean;
  created_at: string;
};
export type FeedbackInput = { category: FeedbackCategory; rating?: number | null; message: string; page?: string | null; email?: string | null; website?: string | null };

// --- Money ---------------------------------------------------------------------------------

/** Digits after the decimal point for a currency, as the browser's ISO 4217 data has it. */
export function currencyDigits(currency: string): number {
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency }).resolvedOptions().maximumFractionDigits ?? 2;
  } catch {
    return 2;
  }
}

/** An amount in minor units (cents; whole rials) for the reader's language. */
export function formatMoney(minor: number, currency: string): string {
  const digits = currencyDigits(currency);
  const value = minor / 10 ** digits;
  try {
    return new Intl.NumberFormat(activeLocale() === "fa" ? "fa-IR" : "en-US", {
      style: "currency",
      currency,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(value);
  } catch {
    return `${value} ${currency}`;
  }
}

/** Parse what an admin typed in major units ("12.50", "۱۲٬۵۰۰") into minor units; NaN if invalid. */
export function toMinor(text: string, currency: string): number {
  const latin = text
    .trim()
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/[,٬\s]/g, "")
    .replace("٫", ".");
  if (!/^\d+(\.\d+)?$/.test(latin)) return NaN;
  const digits = currencyDigits(currency);
  const [whole, frac = ""] = latin.split(".");
  if (frac.length > digits) return NaN;
  return Number(whole) * 10 ** digits + Number(frac.padEnd(digits, "0") || "0");
}

/** The inverse of toMinor, for editing a stored price. */
export function fromMinor(minor: number, currency: string): string {
  const digits = currencyDigits(currency);
  return digits === 0 ? String(minor) : (minor / 10 ** digits).toFixed(digits);
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });
const qs = (params: Record<string, string | number | undefined | null>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
};

// --- An organization's billing ------------------------------------------------------------

export const billing = {
  overview: (t: string) => request<Overview>(`/tenants/${t}/billing`),
  subscribe: (t: string, plan_code: string) => request<PlanChange>(`/tenants/${t}/billing/subscription`, post({ plan_code })),
  change: (t: string, plan_code: string) => request<PlanChange>(`/tenants/${t}/billing/subscription/change`, post({ plan_code })),
  cancel: (t: string) => request<Subscription>(`/tenants/${t}/billing/subscription/cancel`, post({ at_period_end: true })),
  resume: (t: string) => request<Subscription>(`/tenants/${t}/billing/subscription/resume`, post({})),
  invoices: (t: string, offset = 0) => request<Page<Invoice>>(`/tenants/${t}/billing/invoices${qs({ limit: 20, offset })}`),
  payments: (t: string, offset = 0) => request<Page<Payment>>(`/tenants/${t}/billing/payments${qs({ limit: 20, offset })}`),
  payment: (t: string, id: string) => request<{ payment: Payment; invoice: Invoice }>(`/tenants/${t}/billing/payments/${id}`),
  invoice: (t: string, id: string) => request<Invoice>(`/tenants/${t}/billing/invoices/${id}`),
  checkout: (t: string, invoiceId: string, provider: string) =>
    request<Checkout>(`/tenants/${t}/billing/invoices/${invoiceId}/checkout`, post({ provider })),
};

// --- The super admin ----------------------------------------------------------------------

const P = "/platform/billing";
export const platformBilling = {
  plans: () => request<Plan[]>(`${P}/plans`),
  createPlan: (body: PlanInput) => request<Plan>(`${P}/plans`, post(body)),
  updatePlan: (id: string, body: Partial<PlanInput>) => request<Plan>(`${P}/plans/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  settings: () => request<Settings>(`${P}/settings`),
  saveSettings: (values: Record<string, unknown>) => request<Settings>(`${P}/settings`, { method: "PUT", body: JSON.stringify({ values }) }),
  tenants: (offset = 0) => request<Page<TenantRow>>(`${P}/tenants${qs({ limit: 50, offset })}`),
  tenant: (id: string) => request<TenantDetail>(`${P}/tenants/${id}`),
  subscribe: (id: string, plan_code: string, allow_trial = false) =>
    request<PlanChange>(`${P}/tenants/${id}/subscription`, post({ plan_code, allow_trial })),
  change: (id: string, plan_code: string) => request<PlanChange>(`${P}/tenants/${id}/subscription/change`, post({ plan_code })),
  cancel: (id: string, at_period_end: boolean) => request<Subscription>(`${P}/tenants/${id}/subscription/cancel`, post({ at_period_end })),
  invoice: (id: string, body: { currency: string; description: string; amount_minor: number }) => request<Invoice>(`${P}/tenants/${id}/invoices`, post(body)),
  voidInvoice: (invoiceId: string, reason: string) => request<Invoice>(`${P}/invoices/${invoiceId}/void`, post({ reason })),
  recordPayment: (invoiceId: string, body: { reference: string; amount_minor: number; paid_at: string }) =>
    request<Payment>(`${P}/invoices/${invoiceId}/payments`, post(body)),
  payments: (params: { status?: string; offset?: number } = {}) => request<Page<Payment>>(`${P}/payments${qs({ limit: 50, ...params })}`),
  refund: (paymentId: string, body: { amount_minor: number; through_gateway: boolean; reason: string }) =>
    request<Payment>(`${P}/payments/${paymentId}/refund`, post(body)),
  sweep: () => request<Record<string, number>>(`${P}/sweep`, post({})),
  report: (start?: string, end?: string) => request<Report>(`${P}/reports${qs({ start, end })}`),
  costs: () => request<Cost[]>(`${P}/costs`),
  addCost: (body: Omit<Cost, "id">) => request<Cost>(`${P}/costs`, post(body)),
  deleteCost: (id: string) => request<void>(`${P}/costs/${id}`, { method: "DELETE" }),
  status: () => request<PlatformStatus>(`${P}/status`),
  setTenantStatus: (id: string, status: "active" | "suspended", reason: string) =>
    request<TenantRow>(`/platform/tenants/${id}/status`, post({ status, reason })),
  leads: (params: { status?: string; offset?: number } = {}) => request<Page<Lead>>(`${P}/leads${qs({ limit: 50, ...params })}`),
  updateLead: (id: string, body: { status: "new" | "contacted" | "rejected"; admin_note?: string }) =>
    request<Lead>(`${P}/leads/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  approveLead: (id: string, body: LeadApprove) => request<LeadApproved>(`${P}/leads/${id}/approve`, post(body)),
  feedback: (params: { resolved?: boolean; offset?: number } = {}) =>
    request<Page<Feedback>>(`${P}/feedback${qs({ limit: 50, offset: params.offset, resolved: params.resolved === undefined ? undefined : String(params.resolved) })}`),
  resolveFeedback: (id: string, resolved: boolean) => request<Feedback>(`${P}/feedback/${id}`, { method: "PATCH", body: JSON.stringify({ resolved }) }),
};

// --- The public site ----------------------------------------------------------------------

export const site = {
  plans: () => request<PublicPlan[]>("/public/plans"),
  lead: (body: LeadInput) => request<{ received: boolean }>("/public/leads", post(body)),
  feedback: (body: FeedbackInput) => request<{ received: boolean }>("/public/feedback", post(body)),
};
