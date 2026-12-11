"use client";

import { useCallback, useState, type FormEvent } from "react";

import { assessment, type MyAssignment, type MyAssignmentRow } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { workStatusLabels } from "@/lib/messages";

import { Alert, Badge, Button, Card } from "../ui";
import { Section, useSubmit } from "./AcademicsSection";
import { ASSIGNMENT_ACCEPT, FileButton, num } from "./AssignmentsSection";
import { Loading, Table, td, useLoad } from "./shared";

/** Students may also send a short voice recording, which the API accepts for submissions. */
const SUBMISSION_ACCEPT = `${ASSIGNMENT_ACCEPT},audio/mpeg,audio/mp4,audio/ogg,audio/webm,audio/wav`;

function newOpId(): string {
  return crypto.randomUUID();
}

/** The learner's own assignments: what is due, what was sent, the feedback and the grade. */
export function MyAssignmentsSection({ tenantId }: { tenantId: string }) {
  const [rows, reload] = useLoad<MyAssignmentRow[]>(useCallback(() => assessment.mine(tenantId), [tenantId]));
  const [openId, setOpenId] = useState<string | null>(null);
  return (
    <Card title={tr("تکالیف من", "My assignments")}>
      <div className="flex flex-col gap-5">
        <Loading state={rows} empty={(d) => d.length === 0}>
          {(list) => (
            <Table
              caption={tr("تکالیف من", "My assignments")}
              head={[tr("عنوان", "Title"), tr("درس", "Subject"), tr("مهلت", "Due"), tr("وضعیت", "Status"), tr("نمره", "Score")]}
            >
              {list.map((r) => (
                <tr key={r.id}>
                  <td className={td}>
                    <button type="button" className="text-accent underline" onClick={() => setOpenId(r.id)}>
                      {r.title}
                    </button>
                  </td>
                  <td className={td}>
                    {r.subject_name} · {r.teacher_name}
                  </td>
                  <td className={td}>{formatJalaliDateTime(r.due_at)}</td>
                  <td className={td}>
                    <Badge tone={r.work_status === "graded" ? "success" : r.work_status === "returned" ? "danger" : "neutral"}>
                      {workStatusLabels[r.work_status]}
                    </Badge>
                    {r.late ? <span className="ms-2 text-xs text-danger">{tr("با تأخیر", "late")}</span> : null}
                  </td>
                  <td className={td}>{r.score === null ? "—" : `${num(r.score)} / ${num(r.max_score)}`}</td>
                </tr>
              ))}
            </Table>
          )}
        </Loading>
        {openId ? (
          <MyAssignmentDetail
            key={openId}
            tenantId={tenantId}
            assignmentId={openId}
            onChanged={() => void reload()}
            onClose={() => setOpenId(null)}
          />
        ) : null}
      </div>
    </Card>
  );
}

function MyAssignmentDetail({
  tenantId,
  assignmentId,
  onChanged,
  onClose,
}: {
  tenantId: string;
  assignmentId: string;
  onChanged: () => void;
  onClose: () => void;
}) {
  const [one, reload] = useLoad<MyAssignment>(useCallback(() => assessment.myOne(tenantId, assignmentId), [tenantId, assignmentId]));
  return (
    <Loading state={one}>
      {(a) => (
        <section aria-label={a.title} className="flex flex-col gap-4 rounded-[var(--radius-md)] bg-surface-muted p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-lg font-bold">{a.title}</h3>
            <Button variant="ghost" onClick={onClose}>
              {tr("بستن", "Close")}
            </Button>
          </div>
          <p className="text-sm">
            {a.classroom_name} · {a.subject_name} · {a.teacher_name}
          </p>
          <p className="text-sm">
            {tr("مهلت:", "Due:")} {formatJalaliDateTime(a.due_at)}
            {a.submit_until && a.submit_until !== a.due_at
              ? ` · ${tr("ارسال تا", "Can be sent until")} ${formatJalaliDateTime(a.submit_until)}`
              : ""}
          </p>
          {a.instructions ? <p className="whitespace-pre-wrap text-sm">{a.instructions}</p> : null}
          {a.note ? (
            <p className="rounded-[var(--radius-md)] border border-border bg-surface p-3 text-sm">
              {tr("یادداشت معلم برای شما:", "Your teacher's note for you:")} {a.note}
            </p>
          ) : null}
          {a.attachments.length > 0 ? (
            <Section title={tr("پیوست‌های معلم", "Teacher's files")}>
              <div className="flex flex-wrap gap-3">
                {a.attachments.map((f) => (
                  <FileButton key={f.id} tenantId={tenantId} file={f} kind="attachment" />
                ))}
              </div>
            </Section>
          ) : null}
          {a.rubric.length > 0 ? (
            <Section title={tr("معیارهای ارزیابی", "How it is graded")}>
              <ul className="flex flex-col gap-1 text-sm">
                {a.rubric.map((c) => (
                  <li key={c.id}>
                    {c.title}: {num(c.max_points)} {tr("نمره", "points")}
                    {c.description ? ` (${c.description})` : ""}
                  </li>
                ))}
              </ul>
            </Section>
          ) : null}
          {a.group ? (
            <p className="text-sm">
              {tr(`گروه «${a.group.name}»:`, `Group "${a.group.name}":`)} {a.group.members.map((m) => m.display_name).join(tr("، ", ", "))}
            </p>
          ) : null}
          {a.grade ? (
            <Section title={tr("نمره و بازخورد", "Grade and feedback")}>
              <p className="text-base font-bold">
                {num(a.grade.score)} / {num(a.grade.max_score)}
              </p>
              {a.grade.criteria.length > 0 ? (
                <ul className="flex flex-col gap-1 text-sm">
                  {a.grade.criteria.map((c) => {
                    const crit = a.rubric.find((r) => r.id === c.criterion_id);
                    return (
                      <li key={c.criterion_id}>
                        {crit?.title ?? "—"}: {num(c.points)}
                        {crit ? ` / ${num(crit.max_points)}` : ""}
                        {c.comment ? ` (${c.comment})` : ""}
                      </li>
                    );
                  })}
                </ul>
              ) : null}
              {a.grade.feedback ? <p className="whitespace-pre-wrap text-sm">{a.grade.feedback}</p> : null}
            </Section>
          ) : null}
          {a.submission?.status === "returned" ? (
            <Alert>
              {tr("برای اصلاح برگشت داده شد:", "Returned for correction:")} {a.submission.returned_note}
              {a.submission.resubmit_until
                ? ` · ${tr("ارسال دوباره تا", "Send again by")} ${formatJalaliDateTime(a.submission.resubmit_until)}`
                : ""}
            </Alert>
          ) : null}
          {a.submission ? (
            <Section title={tr("ارسال‌های من", "What I sent")}>
              <ol className="flex flex-col gap-3">
                {a.submission.versions.map((v) => (
                  <li key={v.id} className="rounded-[var(--radius-md)] border border-border bg-surface p-3 text-sm">
                    <p className="font-semibold">
                      {tr(`نسخه ${toPersianDigits(v.version)}`, `Version ${v.version}`)} · {v.submitted_by_name} ·{" "}
                      {formatJalaliDateTime(v.created_at)}
                      {v.late ? ` · ${tr("با تأخیر", "late")}` : ""}
                    </p>
                    {v.body ? <p className="mt-2 whitespace-pre-wrap">{v.body}</p> : null}
                    <div className="mt-2 flex flex-wrap gap-3">
                      {v.files.map((f) => (
                        <FileButton key={f.id} tenantId={tenantId} file={f} kind="submission" />
                      ))}
                    </div>
                  </li>
                ))}
              </ol>
            </Section>
          ) : null}
          {a.can_submit ? (
            <SubmitForm
              tenantId={tenantId}
              assignment={a}
              onDone={() => {
                void reload();
                onChanged();
              }}
            />
          ) : (
            <p className="text-sm text-text-muted">
              {a.work_status === "graded"
                ? tr("این کار نمره گرفته است و دیگر ارسال نمی‌شود.", "This work is graded and can no longer be sent.")
                : tr("زمان ارسال این تکلیف تمام شده است.", "Sending is closed for this assignment.")}
            </p>
          )}
        </section>
      )}
    </Loading>
  );
}

function SubmitForm({ tenantId, assignment: a, onDone }: { tenantId: string; assignment: MyAssignment; onDone: () => void }) {
  const [body, setBody] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [inputKey, setInputKey] = useState(0);
  const [error, setError] = useState<string | null>(null);
  // One id per send: kept across retries after a network error, renewed only after a success,
  // so a send that reached the server is never stored twice.
  const [opId, setOpId] = useState(newOpId);
  const { busy, notice, run } = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!body.trim() && files.length === 0) {
      setError(tr("متن پاسخ را بنویسید یا فایلی انتخاب کنید.", "Write an answer or choose a file."));
      return;
    }
    setError(null);
    const ok = await run(async () => {
      await assessment.submit(tenantId, a.id, opId, body, files);
      return tr("کار شما ارسال شد.", "Your work was sent.");
    });
    if (ok) {
      setBody("");
      setFiles([]);
      setInputKey((k) => k + 1);
      setOpId(newOpId());
      onDone();
    }
  }

  const again = a.submission !== null;
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-3">
      <h4 className="font-bold">{again ? tr("ارسال نسخه تازه", "Send a new version") : tr("ارسال پاسخ", "Send your work")}</h4>
      <div className="flex flex-col gap-1">
        <label htmlFor="my-answer" className="text-sm font-medium">
          {tr("متن پاسخ", "Answer")}
        </label>
        <textarea
          id="my-answer"
          rows={5}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base"
        />
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="my-files" className="text-sm font-medium">
          {tr("فایل‌ها (عکس دست‌نوشته، PDF، سند یا صدا)", "Files (photo of handwriting, PDF, document or audio)")}
        </label>
        <input
          key={inputKey}
          id="my-files"
          type="file"
          multiple
          accept={SUBMISSION_ACCEPT}
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          className="text-sm"
        />
      </div>
      {error ? <Alert>{error}</Alert> : null}
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <div>
        <Button type="submit" busy={busy}>
          {tr("ارسال", "Send")}
        </Button>
      </div>
    </form>
  );
}
