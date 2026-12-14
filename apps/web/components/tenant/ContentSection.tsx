"use client";

import { useCallback, useState, type FormEvent } from "react";

import { JalaliDateTimeField } from "@/components/JalaliDate";
import {
  academics,
  lms,
  planning,
  type Classroom,
  type Content,
  type ContentKind,
  type ContentVersion,
  type Course,
  type CurriculumUnit,
  type LearningPath,
  type ProgressReportRow,
  type School,
} from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { contentKindLabels, contentStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { Loading, Table, td, useLoad, type Load } from "./shared";

const KINDS: ContentKind[] = ["lesson", "video", "audio", "pdf", "slide", "handout", "image"];
const ACCEPT: Record<ContentKind, string> = {
  lesson: "",
  video: "video/mp4,video/webm",
  audio: "audio/mpeg,audio/ogg,audio/wav,audio/mp4,audio/webm",
  pdf: "application/pdf",
  slide: "application/pdf,.pptx",
  handout: "application/pdf,.docx",
  image: "image/png,image/jpeg,image/webp",
};

function size(bytes: number): string {
  const mb = bytes / 2 ** 20;
  return mb >= 1 ? tr(`${toPersianDigits(mb.toFixed(1))} مگابایت`, `${mb.toFixed(1)} MB`) : tr(`${toPersianDigits(Math.ceil(bytes / 1024))} کیلوبایت`, `${Math.ceil(bytes / 1024)} KB`);
}

/** Learning content and learning paths of one school (managers; teachers for their classes). */
export function ContentSection({ tenantId, schools, canManage }: { tenantId: string; schools: School[]; canManage: boolean }) {
  const [schoolId, setSchoolId] = useState("");
  const selected = schools.find((s) => s.id === schoolId) ?? schools[0];
  return (
    <Card
      title={tr("محتوای آموزشی", "Learning content")}
      actions={
        <a href={`/learn?tenant=${encodeURIComponent(tenantId)}`} className="text-sm text-accent underline">
          {tr("نمای یادگیرنده", "Learner view")}
        </a>
      }
    >
      {schools.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز مدرسه‌ای در دسترس شما نیست.", "No school is available to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="max-w-sm">
            <Select id="content-school" label={tr("مدرسه", "School")} value={selected?.id ?? ""} onChange={(e) => setSchoolId(e.target.value)}>
              {schools.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </div>
          {selected ? <SchoolContent key={selected.id} tenantId={tenantId} schoolId={selected.id} canManage={canManage} /> : null}
        </div>
      )}
    </Card>
  );
}

function SchoolContent({ tenantId, schoolId, canManage }: { tenantId: string; schoolId: string; canManage: boolean }) {
  const [contents, reload] = useLoad<Content[]>(useCallback(() => lms.listContents(tenantId, schoolId), [tenantId, schoolId]));
  const [courses] = useLoad<Course[]>(useCallback(() => planning.listCourses(tenantId, schoolId), [tenantId, schoolId]));
  const [classrooms] = useLoad<Classroom[]>(useCallback(() => academics.listClassrooms(tenantId, schoolId), [tenantId, schoolId]));
  const [openId, setOpenId] = useState<string | null>(null);
  const list = contents.kind === "ok" ? contents.data : [];
  const rooms = classrooms.kind === "ok" ? classrooms.data : [];
  const open = list.find((c) => c.id === openId) ?? null;
  return (
    <>
      <ContentForm
        tenantId={tenantId}
        schoolId={schoolId}
        courses={courses.kind === "ok" ? courses.data : []}
        classrooms={rooms}
        canManage={canManage}
        onCreated={(c) => {
          void reload();
          setOpenId(c.id);
        }}
      />
      <ContentList contents={contents} onOpen={setOpenId} />
      {open ? (
        <ContentDetail key={open.id} tenantId={tenantId} schoolId={schoolId} content={open} classrooms={rooms} reload={reload} onClose={() => setOpenId(null)} />
      ) : null}
      <PathsPanel tenantId={tenantId} schoolId={schoolId} contents={list} courses={courses.kind === "ok" ? courses.data : []} />
    </>
  );
}

type Form = {
  kind: ContentKind;
  title: string;
  description: string;
  body: string;
  course_id: string;
  unit_id: string;
  required: boolean;
  downloadable: boolean;
  available_from: string;
  available_until: string;
  classroom_ids: string[];
};
const emptyForm: Form = {
  kind: "lesson",
  title: "",
  description: "",
  body: "",
  course_id: "",
  unit_id: "",
  required: false,
  downloadable: true,
  available_from: "",
  available_until: "",
  classroom_ids: [],
};

/** A datetime-local value (the user's clock) as ISO, or null. */
function isoOrNull(local: string): string | null {
  return local ? new Date(local).toISOString() : null;
}

function ContentForm({
  tenantId,
  schoolId,
  courses,
  classrooms,
  canManage,
  onCreated,
}: {
  tenantId: string;
  schoolId: string;
  courses: Course[];
  classrooms: Classroom[];
  canManage: boolean;
  onCreated: (c: Content) => void;
}) {
  const [form, setForm] = useState<Form>(emptyForm);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { busy, notice, run } = useSubmit();
  const [units] = useLoad<CurriculumUnit[]>(
    useCallback(
      () => (form.course_id ? planning.listUnits(tenantId, schoolId, form.course_id) : Promise.resolve([])),
      [tenantId, schoolId, form.course_id],
    ),
  );
  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!form.title.trim()) errs.title = tr("عنوان را وارد کنید.", "Enter a title.");
    if (form.kind === "lesson" && !form.body.trim()) errs.body = tr("متن درسنامه را بنویسید.", "Write the lesson text.");
    if (!canManage && form.classroom_ids.length === 0) errs.classrooms = tr("دست‌کم یکی از کلاس‌های خود را انتخاب کنید.", "Choose at least one of your classes.");
    if (form.available_from && form.available_until && form.available_until <= form.available_from)
      errs.available_until = tr("پایان باید بعد از شروع باشد.", "The end must be after the start.");
    setErrors(errs);
    if (Object.keys(errs).length) return;
    const ok = await run(async () => {
      const c = await lms.createContent(tenantId, schoolId, {
        kind: form.kind,
        title: form.title.trim(),
        description: form.description.trim() || null,
        body: form.kind === "lesson" ? form.body : null,
        course_id: form.course_id || null,
        unit_id: form.unit_id || null,
        required: form.required,
        downloadable: form.downloadable,
        available_from: isoOrNull(form.available_from),
        available_until: isoOrNull(form.available_until),
        classroom_ids: form.classroom_ids,
      });
      onCreated(c);
      return form.kind === "lesson"
        ? tr("محتوا ساخته شد. برای دیدن دانش‌آموزان آن را منتشر کنید.", "Created. Publish it so learners see it.")
        : tr("محتوا ساخته شد. اکنون فایل آن را بارگذاری کنید.", "Created. Now upload its file.");
    });
    if (ok) setForm(emptyForm);
  }

  return (
    <Section title={tr("محتوای جدید", "New content")}>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate>
        <Select id="content-kind" label={tr("نوع", "Kind")} value={form.kind} onChange={(e) => set({ kind: e.target.value as ContentKind })}>
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {contentKindLabels[k]}
            </option>
          ))}
        </Select>
        <Field id="content-title" label={tr("عنوان", "Title")} value={form.title} error={errors.title} onChange={(e) => set({ title: e.target.value })} />
        <Select id="content-course" label={tr("درس (دوره)", "Course")} value={form.course_id} onChange={(e) => set({ course_id: e.target.value, unit_id: "" })}>
          <option value="">{tr("بدون درس", "No course")}</option>
          {courses.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </Select>
        <Select id="content-unit" label={tr("فصل", "Unit")} value={form.unit_id} disabled={!form.course_id} onChange={(e) => set({ unit_id: e.target.value })}>
          <option value="">{tr("بدون فصل", "No unit")}</option>
          {(units.kind === "ok" ? units.data : []).map((u) => (
            <option key={u.id} value={u.id}>
              {u.title}
            </option>
          ))}
        </Select>
        <Field id="content-description" label={tr("توضیح کوتاه", "Short description")} value={form.description} onChange={(e) => set({ description: e.target.value })} />
        <JalaliDateTimeField id="content-from" label={tr("در دسترس از (اختیاری)", "Available from (optional)")} value={form.available_from} onChange={(v) => set({ available_from: v })} />
        <JalaliDateTimeField
          id="content-until"
          
          label={tr("در دسترس تا (اختیاری)", "Available until (optional)")}
          value={form.available_until}
          error={errors.available_until}
          onChange={(v) => set({ available_until: v })} />
        {form.kind === "lesson" ? (
          <div className="flex flex-col gap-1.5 sm:col-span-2">
            <label htmlFor="content-body" className="text-sm font-medium">
              {tr("متن درسنامه", "Lesson text")}
            </label>
            <textarea
              id="content-body"
              rows={6}
              value={form.body}
              aria-invalid={errors.body ? true : undefined}
              aria-describedby={errors.body ? "content-body-error" : undefined}
              onChange={(e) => set({ body: e.target.value })}
              className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base"
            />
            {errors.body ? (
              <p id="content-body-error" className="text-xs text-danger">
                {errors.body}
              </p>
            ) : null}
          </div>
        ) : null}
        <ClassroomChoice
          idPrefix="content-room"
          classrooms={classrooms}
          value={form.classroom_ids}
          error={errors.classrooms}
          onChange={(ids) => set({ classroom_ids: ids })}
        />
        <div className="flex flex-wrap gap-4 text-sm sm:col-span-2">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.required} onChange={(e) => set({ required: e.target.checked })} />
            {tr("الزامی", "Required")}
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.downloadable} onChange={(e) => set({ downloadable: e.target.checked })} />
            {tr("قابل ذخیره برای آفلاین", "Can be kept offline")}
          </label>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" busy={busy}>
            {tr("ساخت محتوا", "Create content")}
          </Button>
        </div>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </Section>
  );
}

function ClassroomChoice({
  idPrefix,
  classrooms,
  value,
  error,
  onChange,
}: {
  idPrefix: string;
  classrooms: Classroom[];
  value: string[];
  error?: string;
  onChange: (ids: string[]) => void;
}) {
  return (
    <fieldset className="flex flex-col gap-2 sm:col-span-2" aria-describedby={error ? `${idPrefix}-error` : undefined}>
      <legend className="text-sm font-medium">{tr("کلاس‌هایی که می‌بینند", "Classes that see it")}</legend>
      <div className="flex flex-wrap gap-3 text-sm">
        {classrooms.length === 0 ? <span className="text-text-muted">{tr("کلاسی تعریف نشده است.", "No classes yet.")}</span> : null}
        {classrooms.map((c) => (
          <label key={c.id} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={value.includes(c.id)}
              onChange={(e) => onChange(e.target.checked ? [...value, c.id] : value.filter((v) => v !== c.id))}
            />
            {c.name}
          </label>
        ))}
      </div>
      {error ? (
        <p id={`${idPrefix}-error`} className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

function ContentList({ contents, onOpen }: { contents: Load<Content[]>; onOpen: (id: string) => void }) {
  return (
    <Section title={tr("فهرست محتوا", "Content list")}>
      <Loading state={contents} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("فهرست محتوا", "Content list")} head={[tr("عنوان", "Title"), tr("نوع", "Kind"), tr("درس / فصل", "Course / unit"), tr("وضعیت", "Status"), tr("فایل", "File")]}>
            {list.map((c) => (
              <tr key={c.id}>
                <td className={td}>
                  <button type="button" className="text-accent underline" onClick={() => onOpen(c.id)}>
                    {c.title}
                  </button>
                </td>
                <td className={td}>{contentKindLabels[c.kind]}</td>
                <td className={td}>{[c.course_title, c.unit_title].filter(Boolean).join(" / ") || "—"}</td>
                <td className={td}>
                  <Badge tone={c.status === "published" ? "success" : "neutral"}>{contentStatusLabels[c.status]}</Badge>
                </td>
                <td className={td}>
                  {c.kind === "lesson"
                    ? "—"
                    : c.current_version
                      ? tr(`نسخه ${toPersianDigits(c.current_version.version)}`, `Version ${c.current_version.version}`)
                      : tr("بارگذاری نشده", "Not uploaded")}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Section>
  );
}

function ContentDetail({
  tenantId,
  schoolId,
  content,
  classrooms,
  reload,
  onClose,
}: {
  tenantId: string;
  schoolId: string;
  content: Content;
  classrooms: Classroom[];
  reload: () => Promise<void>;
  onClose: () => void;
}) {
  const { busy, notice, run } = useSubmit();
  const [file, setFile] = useState<File | null>(null);
  const [audience, setAudience] = useState<string[]>(content.classroom_ids);
  const [versions, reloadVersions] = useLoad<ContentVersion[]>(
    useCallback(() => lms.listVersions(tenantId, schoolId, content.id), [tenantId, schoolId, content.id]),
  );
  const [report, setReport] = useState<ProgressReportRow[] | null>(null);
  const patch = (body: Parameters<typeof lms.updateContent>[3], done: string) =>
    run(async () => {
      await lms.updateContent(tenantId, schoolId, content.id, body);
      await reload();
      return done;
    });
  const roomName = (id: string) => classrooms.find((c) => c.id === id)?.name ?? id;

  return (
    <Section title={tr(`جزئیات «${content.title}»`, `Details of "${content.title}"`)}>
      <div className="flex flex-col gap-4 rounded-[var(--radius-md)] border border-border p-4">
        <p className="text-sm">
          <Badge tone={content.status === "published" ? "success" : "neutral"}>{contentStatusLabels[content.status]}</Badge>{" "}
          {contentKindLabels[content.kind]} · {tr("ردیف نسخه", "Revision")} {toPersianDigits(content.row_version)}
          {content.available_until ? ` · ${tr("تا", "until")} ${formatJalaliDateTime(content.available_until)}` : ""}
        </p>
        {!content.editable ? (
          <p className="text-sm text-text-muted">{tr("این محتوا را دیگری ساخته است؛ فقط می‌توانید آن را ببینید.", "Someone else made this item; you can only view it.")}</p>
        ) : (
          <>
            {content.kind !== "lesson" ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!file) return;
                  void run(async () => {
                    const v = await lms.uploadVersion(tenantId, schoolId, content.id, file);
                    await Promise.all([reload(), reloadVersions()]);
                    return tr(`نسخه ${toPersianDigits(v.version)} بارگذاری شد.`, `Version ${v.version} uploaded.`);
                  });
                }}
              >
                <div className="flex flex-col gap-1.5">
                  <label htmlFor={`file-${content.id}`} className="text-sm font-medium">
                    {tr("فایل", "File")}
                  </label>
                  <input id={`file-${content.id}`} type="file" accept={ACCEPT[content.kind]} onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
                </div>
                <Button type="submit" variant="ghost" busy={busy} disabled={!file}>
                  {tr("بارگذاری فایل", "Upload file")}
                </Button>
              </form>
            ) : null}
            <ClassroomChoice idPrefix={`aud-${content.id}`} classrooms={classrooms} value={audience} onChange={setAudience} />
            <div className="flex flex-wrap gap-2">
              <Button variant="ghost" busy={busy} onClick={() => void patch({ classroom_ids: audience }, tr("مخاطبان ذخیره شد.", "Audience saved."))}>
                {tr("ذخیره مخاطبان", "Save audience")}
              </Button>
              {content.status !== "published" ? (
                <Button busy={busy} onClick={() => void patch({ status: "published", classroom_ids: audience }, tr("منتشر شد.", "Published."))}>
                  {tr("انتشار", "Publish")}
                </Button>
              ) : (
                <Button variant="ghost" busy={busy} onClick={() => void patch({ status: "archived" }, tr("بایگانی شد.", "Archived."))}>
                  {tr("بایگانی", "Archive")}
                </Button>
              )}
              <Button
                variant="ghost"
                busy={busy}
                onClick={() =>
                  void run(async () => {
                    await lms.deleteContent(tenantId, schoolId, content.id);
                    await reload();
                    onClose();
                    return tr("حذف شد.", "Deleted.");
                  })
                }
              >
                {tr("حذف", "Delete")}
              </Button>
            </div>
          </>
        )}
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
        <p className="text-sm">
          {tr("کلاس‌ها:", "Classes:")} {content.classroom_ids.map(roomName).join(tr("، ", ", ")) || "—"}
        </p>
        {content.kind !== "lesson" ? (
          <Loading state={versions} empty={(d) => d.length === 0}>
            {(list) => (
              <Table caption={tr("نسخه‌های فایل", "File versions")} head={[tr("نسخه", "Version"), tr("فایل", "File"), tr("حجم", "Size"), tr("زمان", "When"), ""]}>
                {list.map((v) => (
                  <tr key={v.id}>
                    <td className={td}>{toPersianDigits(v.version)}</td>
                    <td className={td} dir="auto">
                      {v.file_name}
                    </td>
                    <td className={td}>{size(v.size_bytes)}</td>
                    <td className={td}>{formatJalaliDateTime(v.created_at)}</td>
                    <td className={td}>
                      {content.current_version?.id === v.id ? (
                        <Badge tone="success">{tr("نسخه جاری", "Current")}</Badge>
                      ) : content.editable ? (
                        <button
                          type="button"
                          className="text-xs text-accent underline"
                          onClick={() => void patch({ current_version_id: v.id }, tr("نسخه جاری تغییر کرد.", "Current version changed."))}
                        >
                          {tr(`بازگشت به نسخه ${toPersianDigits(v.version)}`, `Go back to version ${v.version}`)}
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </Table>
            )}
          </Loading>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => void lms.progressReport(tenantId, schoolId, content.id).then(setReport)}>
            {tr("گزارش پیشرفت دانش‌آموزان", "Learner progress report")}
          </Button>
          <Button variant="ghost" onClick={onClose}>
            {tr("بستن", "Close")}
          </Button>
        </div>
        {report ? (
          report.length === 0 ? (
            <p className="text-sm text-text-muted">{tr("دانش‌آموزی در کلاس‌های این محتوا نیست.", "No learners in this item's classes.")}</p>
          ) : (
            <Table caption={tr("پیشرفت دانش‌آموزان", "Learner progress")} head={[tr("دانش‌آموز", "Learner"), tr("کلاس", "Class"), tr("پیشرفت", "Progress"), tr("بازدید", "Views"), tr("آخرین بازدید", "Last view")]}>
              {report.map((r) => (
                <tr key={r.student_user_id}>
                  <td className={td}>{r.student_name}</td>
                  <td className={td}>{roomName(r.classroom_id)}</td>
                  <td className={td}>{r.completed_at ? tr("تمام‌شده", "Done") : tr(`${toPersianDigits(r.percent)}٪`, `${r.percent}%`)}</td>
                  <td className={td}>{toPersianDigits(r.view_count)}</td>
                  <td className={td}>{r.last_viewed_at ? formatJalaliDateTime(r.last_viewed_at) : "—"}</td>
                </tr>
              ))}
            </Table>
          )
        ) : null}
      </div>
    </Section>
  );
}

function PathsPanel({ tenantId, schoolId, contents, courses }: { tenantId: string; schoolId: string; contents: Content[]; courses: Course[] }) {
  const [paths, reload] = useLoad<LearningPath[]>(useCallback(() => lms.listPaths(tenantId, schoolId), [tenantId, schoolId]));
  const [title, setTitle] = useState("");
  const [courseId, setCourseId] = useState("");
  const [error, setError] = useState<string | undefined>();
  const { busy, notice, run } = useSubmit();
  return (
    <Section title={tr("مسیرهای یادگیری", "Learning paths")}>
      <form
        className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (!title.trim()) {
            setError(tr("عنوان مسیر را وارد کنید.", "Enter a path title."));
            return;
          }
          setError(undefined);
          void run(async () => {
            await lms.createPath(tenantId, schoolId, { title: title.trim(), course_id: courseId || null, items: [] });
            setTitle("");
            await reload();
            return tr("مسیر ساخته شد. محتواها را به آن اضافه کنید.", "Path created. Add content to it.");
          });
        }}
      >
        <Field id="path-title" label={tr("عنوان مسیر", "Path title")} value={title} error={error} onChange={(e) => setTitle(e.target.value)} />
        <Select id="path-course" label={tr("درس (اختیاری)", "Course (optional)")} value={courseId} onChange={(e) => setCourseId(e.target.value)}>
          <option value="">{tr("بدون درس", "No course")}</option>
          {courses.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </Select>
        <Button type="submit" busy={busy}>
          {tr("ساخت مسیر", "Create path")}
        </Button>
      </form>
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={paths} empty={(d) => d.length === 0}>
        {(list) => (
          <div className="flex flex-col gap-4">
            {list.map((p) => (
              <PathEditor key={`${p.id}-${p.row_version}`} tenantId={tenantId} schoolId={schoolId} path={p} contents={contents} reload={reload} />
            ))}
          </div>
        )}
      </Loading>
    </Section>
  );
}

function PathEditor({
  tenantId,
  schoolId,
  path,
  contents,
  reload,
}: {
  tenantId: string;
  schoolId: string;
  path: LearningPath;
  contents: Content[];
  reload: () => Promise<void>;
}) {
  const [items, setItems] = useState(path.items.map((i) => ({ content_id: i.content_id, required: i.required })));
  const [adding, setAdding] = useState("");
  const { busy, notice, run } = useSubmit();
  const title = (id: string) => contents.find((c) => c.id === id)?.title ?? path.items.find((i) => i.content_id === id)?.title ?? id;
  const move = (index: number, delta: number) =>
    setItems((list) => {
      const next = [...list];
      const [it] = next.splice(index, 1);
      next.splice(index + delta, 0, it!);
      return next;
    });
  const save = (status?: "published" | "draft" | "archived") =>
    run(async () => {
      await lms.updatePath(tenantId, schoolId, path.id, { items, ...(status ? { status } : {}) });
      await reload();
      return status === "published" ? tr("مسیر منتشر شد.", "Path published.") : tr("مسیر ذخیره شد.", "Path saved.");
    });
  return (
    <section aria-label={path.title} className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border p-4">
      <h4 className="text-sm font-bold">
        {path.title} <Badge tone={path.status === "published" ? "success" : "neutral"}>{contentStatusLabels[path.status]}</Badge>
      </h4>
      <ol className="flex flex-col gap-2 text-sm">
        {items.map((it, i) => (
          <li key={it.content_id} className="flex flex-wrap items-center gap-2">
            <span>
              {toPersianDigits(i + 1)}. {title(it.content_id)}
            </span>
            {path.editable ? (
              <>
                <label className="flex items-center gap-1 text-xs">
                  <input
                    type="checkbox"
                    checked={it.required}
                    onChange={(e) => setItems((l) => l.map((x, j) => (j === i ? { ...x, required: e.target.checked } : x)))}
                  />
                  {tr("الزامی", "Required")}
                </label>
                <button type="button" className="text-xs underline" disabled={i === 0} onClick={() => move(i, -1)} aria-label={tr(`بالا بردن ${title(it.content_id)}`, `Move ${title(it.content_id)} up`)}>
                  ↑
                </button>
                <button type="button" className="text-xs underline" disabled={i === items.length - 1} onClick={() => move(i, 1)} aria-label={tr(`پایین بردن ${title(it.content_id)}`, `Move ${title(it.content_id)} down`)}>
                  ↓
                </button>
                <button type="button" className="text-xs text-danger underline" onClick={() => setItems((l) => l.filter((_, j) => j !== i))}>
                  {tr(`برداشتن ${title(it.content_id)}`, `Remove ${title(it.content_id)}`)}
                </button>
              </>
            ) : null}
          </li>
        ))}
      </ol>
      {path.editable ? (
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-56">
            <Select id={`path-add-${path.id}`} label={tr("افزودن محتوا", "Add content")} value={adding} onChange={(e) => setAdding(e.target.value)}>
              <option value="">{tr("انتخاب کنید", "Choose")}</option>
              {contents
                .filter((c) => !items.some((i) => i.content_id === c.id))
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                  </option>
                ))}
            </Select>
          </div>
          <Button
            variant="ghost"
            disabled={!adding}
            onClick={() => {
              setItems((l) => [...l, { content_id: adding, required: true }]);
              setAdding("");
            }}
          >
            {tr("افزودن", "Add")}
          </Button>
          <Button variant="ghost" busy={busy} onClick={() => void save()}>
            {tr("ذخیره مسیر", "Save path")}
          </Button>
          {path.status !== "published" ? (
            <Button busy={busy} onClick={() => void save("published")}>
              {tr(`انتشار مسیر ${path.title}`, `Publish path ${path.title}`)}
            </Button>
          ) : null}
        </div>
      ) : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
    </section>
  );
}
