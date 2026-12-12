import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChildLearningPanel, LearningInsightsSection, MyLearningSection, PrerequisitesEditor } from "@/components/tenant/LearningSection";
import type { School } from "@/lib/api";
import type { ChildLearning, ClassInsight, Learning, Profile, Recommendation, Review, UnitState } from "@/lib/learning";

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

const school = { id: "sc1", name: "دبیرستان نمونه" } as School;
const unit = (id: string, title: string, position: number, extra: Partial<UnitState> = {}): UnitState => ({
  unit_id: id,
  title,
  position,
  status: "not_started",
  mastery: null,
  confidence: 0,
  evidence_count: 0,
  attempts: 0,
  last_evidence_at: null,
  review_due_at: null,
  prerequisite_unit_ids: [],
  ...extra,
});
const u1 = unit("u1", "عددها", 1, { status: "mastered", mastery: 0.83, confidence: 0.6, evidence_count: 2 });
const u2 = unit("u2", "کسرها", 2, { status: "learning", mastery: 0.3, confidence: 0.6, evidence_count: 2, prerequisite_unit_ids: ["u1"] });
const u3 = unit("u3", "معادله", 3);
const rec = (extra: Partial<Recommendation> = {}): Recommendation => ({
  id: "r1",
  student_user_id: "s1",
  kind: "remedial",
  unit_id: "u2",
  unit_title: "کسرها",
  course_title: "ریاضی هفتم",
  reason_code: "low_mastery",
  reason_params: {},
  difficulty: "easy",
  contents: [{ id: "k1", title: "ویدئوی کسرها", kind: "video", completed: false }],
  prerequisite_unit_title: null,
  confidence: 0.6,
  status: "open",
  note: null,
  by_teacher: false,
  created_at: "2026-12-11T08:00:00Z",
  decided_at: null,
  ...extra,
});
const review: Review = {
  id: "v1",
  unit_id: "u1",
  unit_title: "عددها",
  course_title: "ریاضی هفتم",
  due_at: "2026-12-11T08:00:00Z",
  interval_days: 1,
  repetitions: 0,
  lapses: 0,
  state: "learning",
};
const profile = (extra: Partial<Profile> = {}): Profile => ({
  intervention: null,
  engine_intervention: null,
  reasons: null,
  override: null,
  recurring_mistakes: [],
  recent_mean: 0.5,
  previous_mean: null,
  declining: false,
  units_mastered_30d: 1,
  review_retention: null,
  reviews_30d: 0,
  attendance_rate_30d: null,
  contents_completed: 0,
  evidence_count: 4,
  computed_at: "2026-12-11T08:00:00Z",
  ...extra,
});
const mine: Learning = {
  school_id: "sc1",
  student_user_id: "s1",
  student_name: "سارا",
  courses: [{ course_id: "c1", title: "ریاضی هفتم", subject_name: "ریاضی", units: [u1, u2, u3] }],
  recommendations: [rec()],
  reviews_due: [review],
  reviews_upcoming: [],
  profile: profile(),
};

describe("my learning path", () => {
  it("shows suggestions, mastery and reviews, and no label about the learner", async () => {
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/my-learning")) return json(200, [mine]);
      if (url.endsWith("/my-learning/reviews/v1") && method === "POST") return json(200, { ...review, due_at: "2026-12-14T08:00:00Z", repetitions: 1 });
      return undefined;
    });
    const { container } = render(<MyLearningSection tenantId="t1" />);
    expect(await screen.findByText("تمرین جبرانی: کسرها")).toBeTruthy();
    expect(screen.getByText("سطح آسان")).toBeTruthy();
    expect(screen.getByText("ویدئوی کسرها")).toBeTruthy();
    // A unit without enough evidence shows its status, never a made-up number.
    expect(screen.queryByRole("meter", { name: "تسلط معادله" })).toBeNull();
    expect(screen.getAllByText("شروع نشده").length).toBeGreaterThan(0);
    expect(screen.getByRole("meter", { name: "تسلط کسرها" }).getAttribute("aria-valuenow")).toBe("30");
    expect(screen.queryByText(/نیاز به حمایت|زیر نظر/)).toBeNull();
    // Rating a review sends the rating and says when the next one is.
    await userEvent.click(within(screen.getByRole("group", { name: "نتیجه مرور عددها" })).getByRole("button", { name: "خوب بود" }));
    expect(await screen.findByText(/مرور بعدی «عددها»/)).toBeTruthy();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ rating: "good" });
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

const insight: ClassInsight = {
  classroom_id: "r1",
  classroom_name: "هفتم الف",
  subject_id: "sub1",
  subject_name: "ریاضی",
  course_id: "c1",
  course_title: "ریاضی هفتم",
  units: [u1, u2, u3].map((u) => ({ ...u, status: "not_started", mastery: null })),
  students: [
    {
      student_user_id: "s2",
      name: "علی",
      units: {},
      intervention: "support",
      engine_intervention: "support",
      reasons: [{ code: "low_mastery_units", count: 2 }],
      override: null,
      declining: false,
      open_recommendations: 2,
    },
  ],
  hard_units: [{ unit_id: "u2", title: "کسرها", learners_with_evidence: 2, learning: 2, mean_mastery: 0.2 }],
  suggestions: [{ kind: "group_practice", unit_id: "u2", unit_title: "کسرها", student_user_ids: ["s1", "s2"], contents: [] }],
  computed_at: "2026-12-11T08:00:00Z",
};

describe("class insights for a teacher", () => {
  it("lists the teacher's classes, shows hard units and lets the teacher correct the engine", async () => {
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/my-classes"))
        return json(200, [
          { role: "teacher", school_id: "sc1", classroom_id: "r1", classroom_name: "هفتم الف", academic_year_name: "۱۴۰۵", subject_id: "sub1", subject_name: "ریاضی" },
        ]);
      if (url.includes("/classrooms/r1/learning?subject_id=sub1")) return json(200, insight);
      if (url.endsWith("/learners/s2/learning"))
        return json(200, {
          ...mine,
          student_user_id: "s2",
          student_name: "علی",
          profile: profile({ intervention: "support", engine_intervention: "support", reasons: [{ code: "low_mastery_units", count: 2 }] }),
        });
      if (url.endsWith("/recommendations/r1/dismiss") && method === "POST") return json(200, rec({ status: "dismissed" }));
      if (url.endsWith("/learners/s2/support") && method === "PUT")
        return json(200, profile({ intervention: (body as { level: "watch" }).level, engine_intervention: "support" }));
      return undefined;
    });
    const { container } = render(<LearningInsightsSection tenantId="t1" schools={[school]} wholeSchool={false} />);
    expect(await screen.findByText("تمرین گروهی برای چند نفر: کسرها")).toBeTruthy();
    expect(screen.getByRole("table", { name: "سرفصل‌های دشوار" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "جزئیات" }));
    const panel = await screen.findByRole("region", { name: "جزئیات دانش‌آموز" });
    expect(await within(panel).findByText("سرفصل‌های با تسلط پایین: ۲")).toBeTruthy();
    await userEvent.click(within(panel).getByRole("button", { name: "کنار گذاشتن" }));
    expect(await within(panel).findByText(/تا ۳۰ روز تکرار نمی‌شود/)).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/dismiss"))?.body).toEqual({ note: null });
    await userEvent.selectOptions(within(panel).getByLabelText("نظر شما"), "watch");
    await userEvent.type(within(panel).getByLabelText("دلیل (برای ثبت نظر لازم است)"), "با خانواده صحبت شد");
    await userEvent.click(within(panel).getByRole("button", { name: "ثبت نظر" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/support"))).toBe(true));
    expect(calls.find((c) => c.url.endsWith("/support"))?.body).toEqual({ level: "watch", note: "با خانواده صحبت شد" });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("asks the school for its own units when a class has no course yet", async () => {
    mockFetch((url) => {
      if (url.endsWith("/my-classes"))
        return json(200, [{ role: "teacher", school_id: "sc1", classroom_id: "r1", classroom_name: "هفتم الف", academic_year_name: "۱۴۰۵", subject_id: "sub1", subject_name: "ریاضی" }]);
      if (url.includes("/classrooms/r1/learning")) return json(200, { ...insight, course_id: null, course_title: null, units: [], students: [], hard_units: [], suggestions: [] });
      return undefined;
    });
    render(<LearningInsightsSection tenantId="t1" schools={[school]} wholeSchool={false} />);
    expect(await screen.findByText(/هنوز سرفصلی ثبت نشده است/)).toBeTruthy();
  });
});

describe("a guardian's view of learning", () => {
  it("reads in plain words, with no scores", async () => {
    const child: ChildLearning = {
      student_user_id: "s2",
      trend: "declining",
      strengths: [],
      focus: ["عددها", "کسرها"],
      suggestions: ["practice", "talk_to_teacher"],
      reviews_due: 0,
      teacher_watching: true,
      computed_at: "2026-12-11T08:00:00Z",
    };
    mockFetch((url) => (url.endsWith("/my-children/s2/learning") ? json(200, [child]) : undefined));
    const { container } = render(<ChildLearningPanel tenantId="t1" child="s2" />);
    expect(await screen.findByText("کمی افت کرده")).toBeTruthy();
    expect(screen.getByText("نیازمند تمرین: عددها، کسرها")).toBeTruthy();
    expect(screen.getByText(/گفتگو کنید/)).toBeTruthy();
    expect(container.textContent).not.toMatch(/[0-9۰-۹]+٪/);
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("unit prerequisites", () => {
  it("saves the ticked units and shows the cycle refusal", async () => {
    let n = 0;
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/units/u3/prerequisites") && method === "GET") return json(200, { unit_id: "u3", prerequisite_unit_ids: ["u2"] });
      if (url.endsWith("/units/u3/prerequisites") && method === "PUT")
        return n++ === 0
          ? json(200, { unit_id: "u3", prerequisite_unit_ids: ["u1", "u2"] })
          : json(409, { error: { code: "prerequisite_cycle", message: "x" } });
      return undefined;
    });
    render(
      <PrerequisitesEditor
        tenantId="t1"
        schoolId="sc1"
        unit={{ id: "u3", title: "معادله" }}
        units={[
          { id: "u1", title: "عددها" },
          { id: "u2", title: "کسرها" },
          { id: "u3", title: "معادله" },
        ]}
        canManage
      />,
    );
    const fractions = await screen.findByLabelText("کسرها");
    expect((fractions as HTMLInputElement).checked).toBe(true);
    await userEvent.click(screen.getByLabelText("عددها"));
    await userEvent.click(screen.getByRole("button", { name: "ذخیره پیش‌نیازها" }));
    expect(await screen.findByText("پیش‌نیازها ذخیره شد.")).toBeTruthy();
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ prerequisite_unit_ids: ["u2", "u1"] });
    await userEvent.click(screen.getByRole("button", { name: "ذخیره پیش‌نیازها" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
