import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";

import { AssignmentsSection } from "@/components/tenant/AssignmentsSection";
import { MyAssignmentsSection } from "@/components/tenant/MyAssignmentsSection";
import type { Assignment, MyAssignment, Rubric, School, Submission } from "@/lib/api";

vi.mock("@/components/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "teacher-1" } }),
}));

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const school = { id: "s1", tenant_id: "t1", name: "دبستان نمونه", code: "main", timezone: "Asia/Tehran", status: "active", region_id: null, created_at: "" } as School;
const future = new Date(Date.now() + 86_400_000).toISOString();

const rubric: Rubric = {
  id: "rb1",
  school_id: "s1",
  title: "روبریک گزارش",
  description: null,
  archived: false,
  created_by_user_id: "teacher-1",
  in_use: true,
  max_points: "20.00",
  criteria: [
    { id: "c1", position: 1, title: "محتوا", description: null, max_points: "15.00" },
    { id: "c2", position: 2, title: "نگارش", description: null, max_points: "5.00" },
  ],
  row_version: 1,
};

const assignment: Assignment = {
  id: "a1",
  school_id: "s1",
  teacher_assignment_id: "ta1",
  classroom_id: "r1",
  classroom_name: "۷/۱",
  subject_id: "sub1",
  subject_name: "علوم",
  teacher_user_id: "teacher-1",
  teacher_name: "معلم آزمایشی",
  title: "گزارش آزمایش",
  instructions: "گزارش را کامل بنویسید.",
  kind: "individual",
  audience: "class",
  status: "published",
  due_at: future,
  accept_late: false,
  late_until: null,
  max_score: "20.00",
  rubric_id: "rb1",
  unit_id: null,
  published_at: "2026-12-01T00:00:00Z",
  created_by_user_id: "teacher-1",
  attachments: [],
  students: [],
  groups: [],
  counts: { recipients: 2, submitted: 1, late: 0, missing: 1, graded: 0 },
  row_version: 2,
};

const submission: Submission = {
  id: "sub-1",
  assignment_id: "a1",
  student_user_id: "st1",
  group_id: null,
  name: "دانش‌آموز الف",
  members: [{ user_id: "st1", display_name: "دانش‌آموز الف" }],
  status: "submitted",
  late: false,
  current_version: 1,
  first_submitted_at: "2026-12-02T08:00:00Z",
  last_submitted_at: "2026-12-02T08:00:00Z",
  returned_note: null,
  returned_at: null,
  resubmit_until: null,
  versions: [
    { id: "v1", version: 1, body: "پاسخ من", submitted_by_user_id: "st1", submitted_by_name: "دانش‌آموز الف", created_at: "2026-12-02T08:00:00Z", late: false, files: [] },
  ],
  grades: [],
  row_version: 1,
};

describe("teacher assignments", () => {
  it("validates a new assignment and grades work with the rubric", async () => {
    const graded: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && path.endsWith("/grade")) {
        graded.push(JSON.parse(String(init.body)));
        return json(200, { ...submission, status: "graded" });
      }
      if (path.endsWith("/schools/s1/assignments")) return json(200, [assignment]);
      if (path.endsWith("/teacher-assignments"))
        return json(200, [{ id: "ta1", teacher_user_id: "teacher-1", classroom_id: "r1", classroom_name: "۷/۱", subject_name: "علوم" }]);
      if (path.endsWith("/rubrics")) return json(200, [rubric]);
      if (path.endsWith("/assignment-report")) return json(200, []);
      if (path.endsWith("/work"))
        return json(200, [
          { submission_id: "sub-1", student_user_id: "st1", group_id: null, name: "دانش‌آموز الف", members: [], status: "submitted", late: false, versions: 1, last_submitted_at: "2026-12-02T08:00:00Z", score: null },
          { submission_id: null, student_user_id: "st2", group_id: null, name: "دانش‌آموز ب", members: [], status: "not_submitted", late: false, versions: 0, last_submitted_at: null, score: null },
        ]);
      if (path.endsWith("/submissions/sub-1")) return json(200, submission);
      if (path.endsWith("/grade-history")) return json(200, []);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<AssignmentsSection tenantId="t1" schools={[school]} canManage={false} />);
    expect(await screen.findByRole("button", { name: "گزارش آزمایش" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    // A new assignment needs a class, a title and a due time in the future.
    fireEvent.click(screen.getByRole("button", { name: "ساخت تکلیف" }));
    expect(await screen.findByText("کلاس و درس را انتخاب کنید.")).toBeTruthy();
    expect(screen.getByText("عنوان را وارد کنید.")).toBeTruthy();
    expect(screen.getByText("مهلت تحویل را وارد کنید.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "گزارش آزمایش" }));
    const detail = await screen.findByRole("region", { name: "جزئیات «گزارش آزمایش»" });
    expect(within(detail).getByText("دانش‌آموز ب")).toBeTruthy(); // missing work is listed, not clickable
    fireEvent.click(await within(detail).findByRole("button", { name: "دانش‌آموز الف" }));
    expect(await screen.findByText("پاسخ من")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("محتوا (از ۱۵.۰۰)"), { target: { value: "۱۶" } });
    fireEvent.change(screen.getByLabelText("نگارش (از ۵.۰۰)"), { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "ثبت نمره" }));
    expect(await screen.findByText("امتیاز هر معیار را در بازه مجاز وارد کنید.")).toBeTruthy();
    expect(graded).toHaveLength(0);

    fireEvent.change(screen.getByLabelText("محتوا (از ۱۵.۰۰)"), { target: { value: "۱۲/۵" } });
    fireEvent.change(screen.getByLabelText("بازخورد برای دانش‌آموز"), { target: { value: "خوب بود" } });
    fireEvent.click(screen.getByRole("button", { name: "ثبت نمره" }));
    await waitFor(() => expect(graded).toHaveLength(1));
    expect(graded[0]).toMatchObject({
      criteria: [
        { criterion_id: "c1", points: 12.5 },
        { criterion_id: "c2", points: 4 },
      ],
      feedback: "خوب بود",
      reason: null,
    });
  });
});

const mine: MyAssignment = {
  id: "a1",
  title: "گزارش آزمایش",
  classroom_name: "۷/۱",
  subject_name: "علوم",
  teacher_name: "معلم آزمایشی",
  kind: "individual",
  status: "published",
  due_at: future,
  accept_late: false,
  late_until: null,
  max_score: "20.00",
  work_status: "returned",
  late: false,
  score: null,
  can_submit: true,
  instructions: "گزارش را کامل بنویسید.",
  note: "جدول را فراموش نکن",
  attachments: [{ id: "f1", file_name: "راهنما.pdf", mime_type: "application/pdf", size_bytes: 10 }],
  rubric: rubric.criteria,
  group: null,
  submission: {
    id: "sub-1",
    status: "returned",
    late: false,
    returned_note: "نتیجه‌گیری ندارد",
    returned_at: "2026-12-03T08:00:00Z",
    resubmit_until: null,
    versions: submission.versions,
    row_version: 2,
  },
  grade: null,
  submit_until: future,
};

describe("my assignments", () => {
  it("shows returned work and resends with the same operation id after a failure", async () => {
    const sent: string[] = [];
    let attempts = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && path.endsWith("/submissions")) {
        const form = init.body as FormData;
        sent.push(String(form.get("client_op_id")));
        attempts += 1;
        if (attempts === 1) throw new TypeError("network down");
        return json(201, mine);
      }
      if (path.endsWith("/my-assignments")) return json(200, [mine]);
      if (path.endsWith("/my-assignments/a1")) return json(200, mine);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<MyAssignmentsSection tenantId="t1" />);
    fireEvent.click(await screen.findByRole("button", { name: "گزارش آزمایش" }));
    const detail = await screen.findByRole("region", { name: "گزارش آزمایش" });
    expect(within(detail).getByText(/نتیجه‌گیری ندارد/)).toBeTruthy();
    expect(within(detail).getByText(/جدول را فراموش نکن/)).toBeTruthy();
    expect(within(detail).getByRole("button", { name: "باز کردن راهنما.pdf" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    fireEvent.click(within(detail).getByRole("button", { name: "ارسال" }));
    expect(await screen.findByText("متن پاسخ را بنویسید یا فایلی انتخاب کنید.")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("متن پاسخ"), { target: { value: "نسخه اصلاح‌شده" } });
    fireEvent.click(within(detail).getByRole("button", { name: "ارسال" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    fireEvent.click(await within(detail).findByRole("button", { name: "ارسال" }));
    expect(await screen.findByText("کار شما ارسال شد.")).toBeTruthy();
    expect(sent).toHaveLength(2);
    expect(sent[1]).toBe(sent[0]);
  });
});
