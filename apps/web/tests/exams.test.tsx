import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";

import { describeKey, describeResponse } from "@/components/tenant/examText";
import { ExamsSection } from "@/components/tenant/ExamsSection";
import { MyExamsSection } from "@/components/tenant/MyExamsSection";
import type { Bank, Exam, MyExam, Paper, School } from "@/lib/api";

vi.mock("@/components/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "teacher-1" } }),
}));

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const school = { id: "s1", tenant_id: "t1", name: "دبستان نمونه", code: "main", timezone: "Asia/Tehran", status: "active", region_id: null, created_at: "" } as School;
const future = new Date(Date.now() + 86_400_000).toISOString();
const past = new Date(Date.now() - 3_600_000).toISOString();

const bank: Bank = {
  id: "b1",
  school_id: "s1",
  title: "علوم هفتم",
  description: null,
  subject_id: null,
  subject_name: null,
  archived: false,
  created_by_user_id: "teacher-1",
  editable: true,
  question_count: 0,
  categories: [{ id: "c1", name: "فصل ۱", question_count: 0 }],
  row_version: 1,
};

const exam: Exam = {
  id: "e1",
  school_id: "s1",
  teacher_assignment_id: "ta1",
  classroom_id: "r1",
  classroom_name: "۷/۱",
  subject_name: "علوم",
  teacher_user_id: "teacher-1",
  teacher_name: "معلم آزمایشی",
  title: "آزمون فصل ۱",
  instructions: null,
  status: "draft",
  opens_at: past,
  closes_at: future,
  duration_minutes: 30,
  max_attempts: 1,
  attempt_policy: "best",
  shuffle_questions: true,
  shuffle_options: true,
  results_policy: "after_close",
  results_released: false,
  high_stakes: false,
  published_at: null,
  question_count: 0,
  max_score: "0.00",
  counts: { students: 2, started: 0, submitted: 0, pending_review: 0 },
  row_version: 1,
};

describe("answers in words", () => {
  it("reads matching answers by the learner's tokens and by the stored pairs", () => {
    const learner = { left: [{ id: "p1", text: "آب" }, { id: "p2", text: "نمک" }], right: [{ id: "r1", text: "NaCl" }, { id: "r2", text: "H2O" }] };
    expect(describeResponse("matching", learner, { matches: { p1: "r2", p2: "r1" } })).toBe("آب ← H2O؛ نمک ← NaCl");
    const stored = { pairs: [{ id: "p1", left: "آب", right: "H2O" }, { id: "p2", left: "نمک", right: "NaCl" }] };
    expect(describeKey("matching", stored, { matches: { p1: "p1", p2: "p2" } })).toBe("آب ← H2O؛ نمک ← NaCl");
    expect(describeKey("fill_blank", {}, { blanks: [["۱۲", "12"]] })).toBe("1) ۱۲ / 12");
    expect(describeResponse("true_false", {}, { value: false })).toBe("نادرست");
    expect(describeResponse("essay", {}, null)).toBe("بدون پاسخ");
  });
});

describe("teacher exams", () => {
  it("checks a question for its kind and sends the key in the stored shape", async () => {
    const created: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && path.endsWith("/question-banks/b1/questions")) {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        created.push(body);
        return json(201, { id: "q1", bank_id: "b1", archived: false, created_by_user_id: "teacher-1", editable: true, row_version: 1, image: null, ...body, points: "2.00" });
      }
      if (path.endsWith("/question-banks")) return json(200, [bank]);
      if (path.endsWith("/question-banks/b1/questions")) return json(200, { items: [], total: 0, limit: 50, offset: 0 });
      if (path.endsWith("/schools/s1/exams")) return json(200, [exam]);
      if (path.endsWith("/teacher-assignments"))
        return json(200, [{ id: "ta1", teacher_user_id: "teacher-1", classroom_id: "r1", classroom_name: "۷/۱", subject_name: "علوم" }]);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<ExamsSection tenantId="t1" schools={[school]} canManage={false} />);
    expect(await screen.findByRole("button", { name: "آزمون فصل ۱" })).toBeTruthy();
    expect(await screen.findByRole("form", { name: "سؤال جدید" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    // A choice question needs its text, two options and the correct one.
    fireEvent.click(screen.getByRole("button", { name: "افزودن سؤال" }));
    expect(await screen.findByText("متن سؤال را بنویسید.")).toBeTruthy();
    expect(screen.getByText("دست‌کم دو گزینه بنویسید.")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("متن سؤال"), { target: { value: "کدام گاز است؟" } });
    fireEvent.change(screen.getByLabelText("متن گزینه 1"), { target: { value: "اکسیژن" } });
    fireEvent.change(screen.getByLabelText("متن گزینه 2"), { target: { value: "آهن" } });
    fireEvent.click(screen.getByRole("button", { name: "افزودن سؤال" }));
    expect(await screen.findByText("گزینه درست را مشخص کنید.")).toBeTruthy();

    fireEvent.click(screen.getByLabelText("گزینه 1 درست است"));
    fireEvent.change(screen.getByLabelText("بارم"), { target: { value: "۲" } });
    fireEvent.change(screen.getByLabelText("برچسب‌های موضوعی (با ویرگول جدا کنید)"), { target: { value: "گازها، مواد" } });
    fireEvent.click(screen.getByRole("button", { name: "افزودن سؤال" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      kind: "single_choice",
      prompt: "کدام گاز است؟",
      points: 2,
      tags: ["گازها", "مواد"],
      data: { options: [{ id: "o1", text: "اکسیژن" }, { id: "o2", text: "آهن" }], correct: "o1" },
    });
    expect(await screen.findByText("سؤال به بانک اضافه شد.")).toBeTruthy();

    // A fill-in question counts its blanks from the text.
    fireEvent.change(screen.getByLabelText("نوع سؤال"), { target: { value: "fill_blank" } });
    fireEvent.change(screen.getByLabelText("متن سؤال"), { target: { value: "آب در ___ درجه می‌جوشد." } });
    expect(screen.getByLabelText("پاسخ‌های جای خالی 1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "افزودن سؤال" }));
    expect(await screen.findByText("برای هر جای خالی دست‌کم یک پاسخ پذیرفتنی بنویسید.")).toBeTruthy();
  });
});

const paper: Paper = {
  id: "at1",
  exam_id: "e1",
  exam_title: "آزمون فصل ۱",
  number: 1,
  status: "in_progress",
  started_at: past,
  deadline_at: future,
  submitted_at: null,
  server_time: new Date().toISOString(),
  results_visible: false,
  score: null,
  max_score: "3.00",
  questions: [
    {
      exam_question_id: "eq1",
      number: 1,
      kind: "true_false",
      prompt: "آب در صفر درجه یخ می‌زند.",
      points: "1.00",
      image: null,
      data: {},
      response: null,
      revision: 0,
      awarded: null,
      feedback: null,
      key: null,
      explanation: null,
    },
    {
      exam_question_id: "eq2",
      number: 2,
      kind: "matching",
      prompt: "جفت کنید.",
      points: "2.00",
      image: null,
      data: { left: [{ id: "p1", text: "آب" }, { id: "p2", text: "نمک" }], right: [{ id: "r1", text: "NaCl" }, { id: "r2", text: "H2O" }] },
      response: null,
      revision: 0,
      awarded: null,
      feedback: null,
      key: null,
      explanation: null,
    },
  ],
};

const myExam: MyExam = {
  id: "e1",
  title: "آزمون فصل ۱",
  classroom_name: "۷/۱",
  subject_name: "علوم",
  teacher_name: "معلم آزمایشی",
  opens_at: past,
  closes_at: future,
  duration_minutes: 30,
  max_attempts: 1,
  attempts_used: 1,
  state: "open",
  open_attempt_id: "at1",
  can_start: true,
  results_visible: false,
  score: null,
  max_score: "3.00",
  instructions: null,
  question_count: 2,
  high_stakes: false,
  attempts: [{ id: "at1", number: 1, status: "in_progress", started_at: past, deadline_at: future, submitted_at: null, score: null }],
};

describe("student exam", () => {
  it("saves answers with growing revisions and finishes after a confirmation", async () => {
    const saves: { answers: { exam_question_id: string; response: unknown; revision: number }[] }[] = [];
    let finished = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "PUT" && path.endsWith("/attempts/at1/answers")) {
        const body = JSON.parse(String(init.body)) as (typeof saves)[number];
        saves.push(body);
        return json(200, { saved: body.answers.map((a) => ({ exam_question_id: a.exam_question_id, revision: a.revision, accepted: true })), deadline_at: future, server_time: new Date().toISOString() });
      }
      if (init?.method === "POST" && path.endsWith("/attempts/at1/finish")) {
        finished = true;
        return json(200, { ...paper, status: "submitted" });
      }
      if (path.endsWith("/my-exams")) return json(200, [myExam]);
      if (path.endsWith("/my-exams/e1")) return json(200, finished ? { ...myExam, open_attempt_id: null, can_start: false } : myExam);
      if (path.endsWith("/my-exams/e1/attempts/at1"))
        return json(
          200,
          finished
            ? { ...paper, status: "graded", submitted_at: new Date().toISOString(), results_visible: true, score: "1.00", questions: paper.questions.map((q) => ({ ...q, response: q.kind === "true_false" ? { value: true } : null, awarded: q.kind === "true_false" ? "1.00" : "0.00" })) }
            : paper,
        );
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<MyExamsSection tenantId="t1" />);
    fireEvent.click(await screen.findByRole("button", { name: "آزمون فصل ۱" }));
    fireEvent.click(await screen.findByRole("button", { name: "ادامه پاسخ" }));
    expect(await screen.findByRole("timer")).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    fireEvent.click(screen.getByLabelText("درست"));
    fireEvent.change(screen.getByLabelText("آب"), { target: { value: "r2" } });
    await waitFor(() => expect(saves.length).toBeGreaterThan(0), { timeout: 4000 });
    const sent = saves.flatMap((s) => s.answers);
    expect(sent).toContainEqual({ exam_question_id: "eq1", response: { value: true }, revision: 1 });
    expect(sent).toContainEqual({ exam_question_id: "eq2", response: { matches: { p1: "r2" } }, revision: 1 });

    fireEvent.click(screen.getByRole("button", { name: "پایان آزمون" }));
    fireEvent.click(await screen.findByRole("button", { name: "بله، پایان آزمون" }));
    expect(await screen.findByText("نمره: ۱.۰۰ از ۳.۰۰")).toBeTruthy();
    expect(finished).toBe(true);
  });
});
