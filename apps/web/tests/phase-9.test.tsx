import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AIAdminSection } from "@/components/tenant/AIAdminSection";
import { AIAssistantSection } from "@/components/tenant/AIAssistantSection";
import { AITutorSection } from "@/components/tenant/AITutorSection";
import type { AIStatus, Draft, Policy, Usage } from "@/lib/ai";
import type { School } from "@/lib/api";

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

const open: AIStatus = {
  enabled: true,
  configured: true,
  providers: [{ slot: "primary", provider: "openai_compatible", model: "qwen2.5", external: false, usable: true }],
  tutor_available: true,
  reason: null,
  assistant_available: true,
};
const school: School = { id: "sc1", name: "دبیرستان نمونه", code: "s1", timezone: "Asia/Tehran", created_at: "2026-09-01T00:00:00Z" } as School;

const msg = (id: string, role: "user" | "assistant", content: string, extra: object = {}) => ({
  id,
  role,
  mode: "explain",
  content,
  citations: [],
  grounded: false,
  helpful: null,
  created_at: "2026-12-11T08:00:00Z",
  ...extra,
});

describe("AI tutor", () => {
  it("explains why it is closed instead of showing the form", async () => {
    mockFetch((url) => (url.endsWith("/ai/status") ? json(200, { ...open, tutor_available: false, reason: "consent_required" }) : undefined));
    render(<AITutorSection tenantId="t1" />);
    expect(await screen.findByText(/ولی شما باید در پنل والدین رضایت بدهد/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "بپرس" })).toBeNull();
  });

  it("asks with the chosen mode, shows the answer with its source and saves feedback", async () => {
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/tutor") && method === "POST")
        return json(200, {
          conversation_id: "c1",
          question: msg("m1", "user", (body as { message: string }).message, { mode: (body as { mode: string }).mode }),
          answer: msg("m2", "assistant", "فتوسنتز فرایند ساخت غذا در گیاه است [1].", {
            grounded: true,
            citations: [{ n: 1, content_id: "k1", title: "درس فتوسنتز" }],
          }),
        });
      if (url.endsWith("/ai/conversations/c1"))
        return json(200, {
          id: "c1",
          title: "فتوسنتز چیست؟",
          subject_id: null,
          updated_at: "2026-12-11T08:00:00Z",
          messages: [
            msg("m1", "user", "فتوسنتز چیست؟", { mode: "hint" }),
            msg("m2", "assistant", "فتوسنتز فرایند ساخت غذا در گیاه است [1].", { grounded: true, citations: [{ n: 1, content_id: "k1", title: "درس فتوسنتز" }] }),
          ],
        });
      if (url.endsWith("/ai/conversations")) return json(200, []);
      if (url.endsWith("/ai/messages/m2/feedback") && method === "PUT")
        return json(200, msg("m2", "assistant", "فتوسنتز فرایند ساخت غذا در گیاه است [1].", { grounded: true, helpful: true, citations: [{ n: 1, content_id: "k1", title: "درس فتوسنتز" }] }));
      return undefined;
    });
    const { container } = render(<AITutorSection tenantId="t1" />);
    await userEvent.selectOptions(await screen.findByLabelText("چه کمکی می‌خواهید؟"), "hint");
    await userEvent.type(screen.getByLabelText("پرسش شما"), "فتوسنتز چیست؟");
    await userEvent.click(screen.getByRole("button", { name: "بپرس" }));
    expect(await screen.findByText(/فرایند ساخت غذا/)).toBeTruthy();
    expect(screen.getByText("[1] درس فتوسنتز")).toBeTruthy();
    const ask = calls.find((c) => c.url.endsWith("/ai/tutor"));
    expect(ask?.body).toEqual({ message: "فتوسنتز چیست؟", mode: "hint", conversation_id: null });
    await userEvent.click(await screen.findByRole("button", { name: "مفید بود" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "مفید بود" }).getAttribute("aria-pressed")).toBe("true"));
    expect(calls.find((c) => c.url.endsWith("/feedback"))?.body).toEqual({ helpful: true });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("shows the server's limit message", async () => {
    mockFetch((url, method) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/tutor") && method === "POST") return json(429, { error: { code: "ai_daily_limit", message: "x" } });
      return undefined;
    });
    render(<AITutorSection tenantId="t1" />);
    await userEvent.type(await screen.findByLabelText("پرسش شما"), "سؤال");
    await userEvent.click(screen.getByRole("button", { name: "بپرس" }));
    expect(await screen.findByText(/سهم امروز شما از دستیار هوشمند تمام شده است/)).toBeTruthy();
  });
});

const questionDraft = (status: Draft["status"]): Draft => ({
  id: "d1",
  kind: "questions",
  status,
  title: "کسرها",
  input: { topic: "کسرها" },
  output:
    status === "pending"
      ? null
      : {
          questions: [
            { kind: "single_choice", prompt: "نصف ۸ چند است؟", data: { options: [{ id: "a", text: "۲" }, { id: "b", text: "۴" }] } },
            { kind: "true_false", prompt: "۱/۲ از ۱/۳ بزرگ‌تر است.", data: {} },
          ],
          rejected: 1,
        },
  error_code: null,
  created_at: "2026-12-11T08:00:00Z",
  updated_at: "2026-12-11T08:00:00Z",
});

describe("teacher's AI assistant", () => {
  it("requests a question draft and adds only the picked questions to a bank", async () => {
    let drafts: Draft[] = [];
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/drafts") && method === "POST") {
        drafts = [questionDraft("ready")];
        return json(202, { ...questionDraft("pending"), input: body });
      }
      if (url.endsWith("/ai/drafts")) return json(200, drafts);
      if (url.endsWith("/question-banks")) return json(200, [{ id: "b1", title: "بانک ریاضی", editable: true, archived: false }]);
      if (url.endsWith("/ai/drafts/d1/accept-questions")) return json(201, { question_ids: ["q2"] });
      return undefined;
    });
    const { container } = render(<AIAssistantSection tenantId="t1" schools={[school]} canManageContent={false} />);
    await userEvent.selectOptions(await screen.findByLabelText("نوع"), "questions");
    await userEvent.type(screen.getByLabelText("موضوع"), "کسرها");
    await userEvent.clear(screen.getByLabelText("تعداد سؤال"));
    await userEvent.type(screen.getByLabelText("تعداد سؤال"), "3");
    await userEvent.click(screen.getByRole("button", { name: "بنویس" }));
    const create = calls.find((c) => c.url.endsWith("/ai/drafts") && c.method === "POST");
    expect(create?.body).toMatchObject({ kind: "questions", topic: "کسرها", count: 3, question_kind: null, exam_id: null });
    expect(await screen.findByText("نصف ۸ چند است؟")).toBeTruthy();
    expect(screen.getByText(/سؤال ناقص بود و کنار گذاشته شد/)).toBeTruthy();
    await userEvent.click(screen.getByRole("checkbox", { name: "انتخاب سؤال ۱" }));
    await userEvent.selectOptions(screen.getByLabelText("بانک سؤال"), "b1");
    await userEvent.click(screen.getByRole("button", { name: "افزودن سؤال‌های انتخاب‌شده" }));
    expect(await screen.findByText("۱ سؤال به بانک اضافه شد.")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/accept-questions"))?.body).toEqual({ bank_id: "b1", indexes: [1], points: 1 });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("asks for an exam for a class report and does not send material", async () => {
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/exams")) return json(200, [{ id: "e1", title: "آزمون کسرها" }]);
      if (url.endsWith("/ai/drafts") && method === "POST") return json(202, { ...questionDraft("pending"), kind: "class_report" });
      return undefined;
    });
    render(<AIAssistantSection tenantId="t1" schools={[school]} canManageContent={false} />);
    await userEvent.selectOptions(await screen.findByLabelText("نوع"), "class_report");
    await userEvent.type(screen.getByLabelText("موضوع"), "تحلیل");
    await userEvent.click(screen.getByRole("button", { name: "بنویس" }));
    expect(await screen.findByText("آزمونی را انتخاب کنید.")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await userEvent.selectOptions(screen.getByLabelText("آزمون"), "e1");
    await userEvent.click(screen.getByRole("button", { name: "بنویس" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ kind: "class_report", exam_id: "e1", material: null, content_id: null }));
  });

  it("shows why a draft failed and tries it again", async () => {
    const failed = { ...questionDraft("failed"), output: null, error_code: "ai_provider_failed" };
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/drafts")) return json(200, [failed]);
      if (url.endsWith("/ai/drafts/d1/retry") && method === "POST") return json(202, { ...failed, status: "pending" });
      return undefined;
    });
    render(<AIAssistantSection tenantId="t1" schools={[school]} canManageContent={false} />);
    const row = (await screen.findByText("کسرها")).closest("li") as HTMLElement;
    await userEvent.click(within(row).getByRole("button", { name: "مشاهده" }));
    expect(within(row).getByText(/دستیار هوشمند پاسخ نداد/)).toBeTruthy();
    await userEvent.click(within(row).getByRole("button", { name: "تلاش دوباره" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/retry"))).toBe(true));
  });

  it("is closed when the organization turned AI off", async () => {
    mockFetch((url) => (url.endsWith("/ai/status") ? json(200, { ...open, enabled: false, assistant_available: false, tutor_available: false, reason: "disabled" }) : undefined));
    render(<AIAssistantSection tenantId="t1" schools={[school]} canManageContent />);
    expect(await screen.findByText("هوش مصنوعی برای این سازمان خاموش است.")).toBeTruthy();
    expect(screen.queryByLabelText("موضوع")).toBeNull();
  });
});

const policy: Policy = {
  enabled: true,
  tutor_enabled: true,
  allow_external: false,
  block_during_exams: true,
  consent_required_under_age: 18,
  student_daily_tokens: 20000,
  staff_daily_tokens: 200000,
  monthly_budget_usd: "25.00",
  updated_at: null,
};
const usage: Usage = {
  since: "2026-11-12",
  until: "2026-12-11",
  requests: 5,
  learners: 1,
  staff: 1,
  input_tokens: 600,
  output_tokens: 160,
  cost_usd: "0.0004",
  month_cost_usd: "0.0004",
  monthly_budget_usd: "25.00",
  fallback_requests: 0,
  flagged_requests: 1,
  rows: [{ day: "2026-12-11", feature: "tutor", status: "ok", requests: 2, input_tokens: 240, output_tokens: 80, cost_usd: "0.0004" }],
};

describe("AI settings", () => {
  it("saves the policy, clears an emptied budget and shows counts only", async () => {
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/policy") && method === "PATCH") return json(200, { ...policy, ...(body as object), monthly_budget_usd: null, updated_at: "2026-12-11T09:00:00Z" });
      if (url.endsWith("/ai/policy")) return json(200, policy);
      if (url.includes("/ai/usage")) return json(200, usage);
      return undefined;
    });
    const { container } = render(<AIAdminSection tenantId="t1" />);
    expect(await screen.findByText("qwen2.5")).toBeTruthy();
    expect(await screen.findByText("نیازمند توجه")).toBeTruthy();
    expect(screen.getByText("معلم هوشمند")).toBeTruthy();
    await userEvent.click(screen.getByLabelText(/استفاده از سرویس بیرونی مجاز باشد/));
    await userEvent.clear(screen.getByLabelText(/سقف هزینه ماهانه/));
    await userEvent.click(screen.getByRole("button", { name: "ذخیره سیاست" }));
    expect(await screen.findByText("سیاست ذخیره شد.")).toBeTruthy();
    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.body).toMatchObject({ allow_external: true, clear_budget: true, consent_required_under_age: 18 });
    expect(patch?.body).not.toHaveProperty("monthly_budget_usd");
    await userEvent.selectOptions(screen.getByLabelText("بازه"), "7");
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/ai/usage?days=7"))).toBe(true));
    // The saved message stays and the form shows what the server kept, without a reload.
    expect(screen.getByText("سیاست ذخیره شد.")).toBeTruthy();
    expect((screen.getByLabelText(/استفاده از سرویس بیرونی مجاز باشد/) as HTMLInputElement).checked).toBe(true);
    expect(calls.filter((c) => c.url.endsWith("/ai/policy") && c.method === "GET")).toHaveLength(1);
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("refuses an age outside 0 to 25 before sending", async () => {
    const calls = mockFetch((url) => {
      if (url.endsWith("/ai/status")) return json(200, open);
      if (url.endsWith("/ai/policy")) return json(200, policy);
      if (url.includes("/ai/usage")) return json(200, usage);
      return undefined;
    });
    render(<AIAdminSection tenantId="t1" />);
    const age = await screen.findByLabelText(/رضایت ولی لازم است/);
    await userEvent.clear(age);
    await userEvent.type(age, "40");
    await userEvent.click(screen.getByRole("button", { name: "ذخیره سیاست" }));
    expect(await screen.findByText("سن بین ۰ و ۲۵ است.")).toBeTruthy();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });
});
