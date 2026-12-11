import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";

import { LearnerApp } from "@/components/learn/LearnerApp";
import { ContentSection } from "@/components/tenant/ContentSection";
import type { Content, LearnerContent, School } from "@/lib/api";
import type { Snapshot, SyncEngine } from "@/lib/offline/engine";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const lesson: LearnerContent = {
  id: "c1",
  school_id: "s1",
  kind: "lesson",
  title: "درسنامه عددهای صحیح",
  description: null,
  body: "عدد صحیح یعنی ...",
  course_id: "co1",
  course_title: "ریاضی هفتم",
  unit_id: "u1",
  unit_title: "فصل ۱",
  unit_position: 1,
  subject_name: "ریاضی",
  required: true,
  downloadable: true,
  available_until: null,
  version: null,
  updated_at: null,
  row_version: 2,
};
const video: LearnerContent = {
  ...lesson,
  id: "c2",
  kind: "video",
  title: "فیلم کلاس",
  body: null,
  required: false,
  version: { id: "v1", version: 1, file_name: "a.mp4", mime_type: "video/mp4", size_bytes: 10, sha256: "x", created_at: "2026-12-01T00:00:00Z" },
};

function fakeEngine(snap: Snapshot) {
  const engine = {
    tenantId: "t1",
    snapshot: vi.fn(async () => snap),
    subscribe: vi.fn(() => () => undefined),
    sync: vi.fn(async () => undefined),
    purgeExpired: vi.fn(async () => undefined),
    recordProgress: vi.fn(async () => undefined),
    saveNote: vi.fn(async () => undefined),
    resolveConflict: vi.fn(async () => undefined),
    saveFile: vi.fn(async () => undefined),
    removeFile: vi.fn(async () => undefined),
  };
  return engine as typeof engine & SyncEngine;
}

const baseSnap: Snapshot = {
  owner: { userId: "u1", tenantId: "t1", displayName: "دانش‌آموز" },
  contents: [lesson, video],
  paths: [{ id: "p1", school_id: "s1", title: "مسیر فصل ۱", description: null, course_title: "ریاضی هفتم", items: [{ content_id: "c1", position: 1, required: true }], row_version: 2 }],
  progress: { c1: { content_id: "c1", percent: 40, position_seconds: 0, time_spent_seconds: 60, view_count: 1, first_viewed_at: null, last_viewed_at: null, completed_at: null, updated_at: null, row_version: 1 } },
  notes: {},
  files: {},
  conflicts: [],
  pending: 2,
  lastSync: null,
};

describe("learner app", () => {
  it("works offline from the local copy and records activity locally", async () => {
    const engine = fakeEngine(baseSnap);
    const { container } = render(<LearnerApp engine={engine} online={false} />);
    expect(await screen.findByText("آفلاین")).toBeTruthy();
    expect(screen.getByText("۲ تغییر در انتظار ارسال")).toBeTruthy();
    const library = screen.getByRole("region", { name: "محتوای آموزشی من" });
    expect(within(library).getByText("در دسترس آفلاین")).toBeTruthy(); // a lesson is text
    // A file that was not kept cannot be fetched offline, and offers no download.
    expect(within(library).queryByRole("button", { name: /ذخیره فیلم کلاس/ })).toBeNull();
    expect(screen.getByRole("region", { name: "مسیر فصل ۱" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    fireEvent.click(within(library).getByRole("button", { name: "درسنامه عددهای صحیح" }));
    expect(await screen.findByText("عدد صحیح یعنی ...")).toBeTruthy();
    await waitFor(() => expect(engine.recordProgress).toHaveBeenCalledWith("c1", { viewed: true }));
    fireEvent.click(screen.getByRole("button", { name: "علامت‌گذاری به‌عنوان تمام‌شده" }));
    await waitFor(() => expect(engine.recordProgress).toHaveBeenCalledWith("c1", { completed: true }));
    fireEvent.change(screen.getByLabelText("یادداشت من"), { target: { value: "نکته مهم" } });
    fireEvent.click(screen.getByRole("button", { name: "ذخیره یادداشت" }));
    await waitFor(() => expect(engine.saveNote).toHaveBeenCalledWith("c1", "نکته مهم"));
    expect(engine.sync).not.toHaveBeenCalled(); // nothing is sent while offline
  });

  it("asks the learner to resolve a note conflict", async () => {
    const engine = fakeEngine({
      ...baseSnap,
      conflicts: [{ content_id: "c1", mine: "متن رایانه", server: { content_id: "c1", body: "متن گوشی", updated_at: null, row_version: 3 } }],
    });
    render(<LearnerApp engine={engine} online />);
    expect(await screen.findByText(/در دستگاه دیگری هم تغییر کرده است/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "نگه‌داشتن نسخه سرور" }));
    await waitFor(() => expect(engine.resolveConflict).toHaveBeenCalledWith("c1", "server"));
    await waitFor(() => expect(engine.sync).toHaveBeenCalled()); // online: syncs on open
  });
});

describe("content management", () => {
  const school = { id: "s1", tenant_id: "t1", name: "دبستان نمونه", code: "main", timezone: "Asia/Tehran", status: "active", region_id: null, created_at: "" } as School;
  const item: Content = {
    id: "c9",
    school_id: "s1",
    kind: "pdf",
    title: "جزوه فصل ۱",
    description: null,
    body: null,
    course_id: null,
    course_title: null,
    unit_id: null,
    unit_title: null,
    subject_id: null,
    subject_name: null,
    grade_level_id: null,
    status: "draft",
    required: false,
    downloadable: true,
    available_from: null,
    available_until: null,
    current_version: null,
    classroom_ids: [],
    created_by_user_id: "u1",
    editable: true,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: null,
    row_version: 1,
  };

  it("creates an item for chosen classes and validates the lesson text", async () => {
    const posted: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && path.endsWith("/contents")) {
        posted.push(JSON.parse(String(init.body)));
        return json(201, { ...item, kind: "lesson", title: "درس تازه" });
      }
      if (path.endsWith("/contents")) return json(200, [item]);
      if (path.endsWith("/courses")) return json(200, []);
      if (path.endsWith("/classrooms")) return json(200, [{ id: "r1", name: "۷/۱" }]);
      if (path.endsWith("/learning-paths")) return json(200, []);
      if (path.endsWith("/versions")) return json(200, []);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<ContentSection tenantId="t1" schools={[school]} canManage={false} />);
    expect(await screen.findByRole("button", { name: "جزوه فصل ۱" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);
    fireEvent.change(screen.getByLabelText("عنوان"), { target: { value: "درس تازه" } });
    fireEvent.click(screen.getByRole("button", { name: "ساخت محتوا" }));
    expect(await screen.findByText("متن درسنامه را بنویسید.")).toBeTruthy();
    expect(screen.getByText("دست‌کم یکی از کلاس‌های خود را انتخاب کنید.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("متن درسنامه"), { target: { value: "متن" } });
    fireEvent.click(await screen.findByRole("checkbox", { name: "۷/۱" }));
    fireEvent.click(screen.getByRole("button", { name: "ساخت محتوا" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ kind: "lesson", title: "درس تازه", body: "متن", classroom_ids: ["r1"] });
  });
});
