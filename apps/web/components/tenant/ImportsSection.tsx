"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { api, SETUP_SHEETS, type ImportBatch, type ImportBatchDetail, type ImportKind, type ImportRow, type School } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  importIssueLabels,
  importIssueText,
  importKindLabels,
  importRowStatusLabels,
  importStatusLabels,
  setupRowStatusLabels,
  setupSheetLabels,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Select } from "../ui";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const POLL_MS = 2000;
const busyStatuses = new Set(["validating", "committing"]);

function statusTone(status: ImportBatch["status"]): "neutral" | "success" | "danger" {
  if (status === "committed" || status === "validated") return "success";
  if (status === "invalid" || status === "failed") return "danger";
  return "neutral";
}

function save(blob: Blob, name: string) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

/** Bulk import of students or teachers from an Excel file, processed in the background. */
export function ImportsSection({ tenantId, schools, onImported }: { tenantId: string; schools: School[]; onImported: () => void }) {
  const fetchBatches = useCallback(() => api.listImports(tenantId), [tenantId]);
  const [batches, reload] = useLoad<ImportBatch[]>(fetchBatches);
  const [kind, setKind] = useState<ImportKind>("students");
  const [schoolId, setSchoolId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>();
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  // Poll while the worker is validating or committing something.
  const working = batches.kind === "ok" && batches.data.some((b) => busyStatuses.has(b.status));
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => void reload(), POLL_MS);
    return () => clearInterval(timer);
  }, [working, reload]);

  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setNotice(null);
    const school = schoolId || schools[0]?.id || "";
    if (!school) {
      setNotice({ tone: "danger", text: tr("ابتدا یک مدرسه بسازید.", "Create a school first.") });
      return;
    }
    if (!file) {
      setFileError(tr("فایل اکسل را انتخاب کنید.", "Choose an Excel file."));
      return;
    }
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      setFileError(tr("فقط فایل ‎.xlsx‎ پذیرفته می‌شود.", "Only .xlsx files are accepted."));
      return;
    }
    setFileError(undefined);
    setBusy(true);
    try {
      const batch = await api.uploadImport(tenantId, { kind, schoolId: school, file });
      setNotice({ tone: "success", text: tr("فایل دریافت شد و در حال بررسی است.", "File received; it is being checked.") });
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setOpen(batch.id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function template(sample = false) {
    const name =
      kind === "school_setup"
        ? sample
          ? "school-setup-sample.xlsx"
          : "school-setup-template.xlsx"
        : kind === "students"
          ? "students-template.xlsx"
          : "teachers-template.xlsx";
    try {
      save(await api.importTemplate(tenantId, kind, sample), name);
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    }
  }

  const schoolName = (id: string) => schools.find((s) => s.id === id)?.name ?? "—";

  return (
    <Card title={tr("ورود گروهی از اکسل", "Bulk import from Excel")}>
      <p className="mb-4 text-sm text-text-muted">
        {kind === "school_setup"
          ? tr(
              "یک فایل اکسل با یک برگه برای هر نوع اطلاعات: سال‌های تحصیلی، پایه‌ها، رشته‌ها، درس‌ها، کلاس‌ها، دوره‌ها، معلمان، دانش‌آموزان (با کلاس)، اولیا (با فرزند)، تخصیص معلم، برنامه هفتگی و تعطیلات. تاریخ‌ها شمسی‌اند. ابتدا کل فایل به‌صورت آزمایشی اجرا و پیش‌نمایش هر ردیف نشان داده می‌شود؛ تا «ثبت» را نزنید چیزی تغییر نمی‌کند. چیزی که از قبل هست تغییر نمی‌کند. راهنمای کامل در برگه اول قالب است.",
              "One Excel file with a sheet for each kind of data: academic years, grade levels, fields, subjects, classes, courses, teachers, students (with their class), guardians (with their child), teacher assignments, the weekly timetable and holidays. Dates are Jalali. The whole file is first run as a trial and every row is previewed; nothing changes until you commit. Existing data is left unchanged. The template's first sheet is a full guide.",
            )
          : tr(
              "فایل اکسل با ستون‌های «نام و نام خانوادگی»، «ایمیل» و (اختیاری) «تلفن همراه». ابتدا همه ردیف‌ها بررسی می‌شود و پس از تأیید شما حساب‌ها ساخته می‌شوند. برای حساب‌های جدید رمز موقت ساخته می‌شود که فقط یک بار و تا ۲۴ ساعت قابل دریافت است و در اولین ورود باید عوض شود.",
              "An Excel file with the columns \"Full name\", \"Email\" and (optional) \"Mobile phone\". Every row is checked first; accounts are created only after you confirm. New accounts get a temporary password that can be downloaded once, within 24 hours, and must be changed at first sign-in.",
            )}
      </p>
      <form onSubmit={upload} noValidate aria-label={tr("بارگذاری فایل اکسل", "Upload Excel file")} className="grid gap-4 sm:grid-cols-3">
        {notice ? (
          <div className="sm:col-span-3">
            <Alert tone={notice.tone}>{notice.text}</Alert>
          </div>
        ) : null}
        <Select id="imp-kind" label={tr("نوع", "Type")} value={kind} onChange={(e) => setKind(e.target.value as ImportKind)}>
          {Object.entries(importKindLabels).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </Select>
        <Select id="imp-school" label={tr("مدرسه", "School")} value={schoolId || schools[0]?.id || ""} onChange={(e) => setSchoolId(e.target.value)}>
          {schools.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="imp-file" className="text-sm font-medium">
            {tr("فایل اکسل", "Excel file")}
          </label>
          <input
            id="imp-file"
            ref={fileInput}
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            aria-invalid={fileError ? true : undefined}
            aria-describedby={fileError ? "imp-file-error" : undefined}
            className="w-full min-w-0 text-sm file:me-3 file:rounded-[var(--radius-md)] file:border file:border-border file:bg-surface-muted file:px-3 file:py-2"
          />
          {fileError ? (
            <p id="imp-file-error" className="text-xs text-danger">
              {fileError}
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2 sm:col-span-3">
          <Button type="submit" busy={busy}>
            {tr("بارگذاری و بررسی", "Upload and check")}
          </Button>
          <Button type="button" variant="ghost" onClick={() => void template()}>
            {tr("دریافت فایل نمونه", "Download template")}
          </Button>
          {kind === "school_setup" ? (
            <Button type="button" variant="ghost" onClick={() => void template(true)}>
              {tr("دریافت مثال پرشده", "Download a filled example")}
            </Button>
          ) : null}
        </div>
      </form>

      <div className="mt-5">
        <Loading state={batches} empty={(d) => d.length === 0}>
          {(list) => (
            <ul className="flex flex-col gap-2">
              {list.map((b) => (
                <li key={b.id} className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="min-w-0 font-medium break-all">{b.file_name}</span>
                    <span className="text-text-muted">
                      {importKindLabels[b.kind]} · {schoolName(b.school_id)} · {formatJalaliDateTime(b.created_at)}
                    </span>
                    <Badge tone={statusTone(b.status)}>{importStatusLabels[b.status]}</Badge>
                    <Button variant="ghost" aria-expanded={open === b.id} onClick={() => setOpen(open === b.id ? null : b.id)}>
                      {tr("جزئیات", "Details")}
                    </Button>
                  </div>
                  {open === b.id ? (
                    <ImportDetail
                      tenantId={tenantId}
                      batch={b}
                      onChanged={async () => {
                        await reload();
                        onImported();
                      }}
                    />
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Loading>
      </div>
    </Card>
  );
}

function ImportDetail(props: { tenantId: string; batch: ImportBatch; onChanged: () => Promise<void> }) {
  return props.batch.kind === "school_setup" ? <SetupDetail {...props} /> : <PeopleDetail {...props} />;
}

function PeopleDetail({ tenantId, batch, onChanged }: { tenantId: string; batch: ImportBatch; onChanged: () => Promise<void> }) {
  // Refetch the rows whenever the batch moves on (the list above polls the status).
  const fetchDetail = useCallback(
    () => api.getImport(tenantId, batch.id),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tenantId, batch.id, batch.status, batch.credentials_available],
  );
  const [detail] = useLoad<ImportBatchDetail>(fetchDetail);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [onlyProblems, setOnlyProblems] = useState(true);

  async function commit() {
    setBusy(true);
    setNotice(null);
    try {
      await api.commitImport(tenantId, batch.id);
      await onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function credentials() {
    setBusy(true);
    setNotice(null);
    try {
      save(await api.takeImportCredentials(tenantId, batch.id), "temporary-passwords.csv");
      setNotice({ tone: "success", text: tr("فایل رمزهای موقت دریافت شد. آن را امن نگه دارید؛ دوباره قابل دریافت نیست.", "Temporary passwords downloaded. Keep the file safe; it cannot be downloaded again.") });
      await onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const n = (v: number) => toPersianDigits(v);
  return (
    <section aria-label={tr(`جزئیات ${batch.file_name}`, `Details of ${batch.file_name}`)} className="mt-3 flex flex-col gap-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {batch.error ? <Alert>{importIssueLabels[batch.error] ?? batch.error}</Alert> : null}
      <p>
        {batch.status === "committed"
          ? tr(
              `${n(batch.created_accounts)} حساب جدید ساخته شد و ${n(batch.linked_accounts)} حساب موجود عضو شد.`,
              `${batch.created_accounts} new accounts created and ${batch.linked_accounts} existing accounts added.`,
            )
          : tr(
              `${n(batch.total_rows)} ردیف: ${n(batch.valid_rows)} معتبر، ${n(batch.invalid_rows)} نامعتبر.`,
              `${batch.total_rows} rows: ${batch.valid_rows} valid, ${batch.invalid_rows} invalid.`,
            )}
      </p>
      <div className="flex flex-wrap gap-2">
        {batch.status === "validated" ? (
          <Button busy={busy} onClick={() => void commit()}>
            {tr(`ثبت ${n(batch.valid_rows)} ردیف معتبر`, `Commit ${batch.valid_rows} valid rows`)}
          </Button>
        ) : null}
        {batch.credentials_available ? (
          <Button busy={busy} onClick={() => void credentials()}>
            {tr("دریافت رمزهای موقت (یک‌بار)", "Download temporary passwords (once)")}
          </Button>
        ) : null}
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />
          {tr("فقط ردیف‌های دارای ایراد", "Only rows with problems")}
        </label>
      </div>
      <Loading state={detail}>
        {(d) => {
          const rows = onlyProblems ? d.rows.filter((r) => r.issues.length > 0 || r.status === "invalid") : d.rows;
          return rows.length === 0 ? (
            <p className="text-text-muted">{tr("ردیفی برای نمایش نیست.", "No rows to show.")}</p>
          ) : (
            <Table caption={tr(`ردیف‌های ${batch.file_name}`, `Rows of ${batch.file_name}`)} head={[tr("ردیف", "Row"), tr("نام", "Name"), tr("ایمیل", "Email"), tr("وضعیت", "Status"), tr("توضیح", "Notes")]}>
              {rows.map((r) => (
                <tr key={r.row_number}>
                  <td className={td}>{n(r.row_number)}</td>
                  <td className={td}>{r.display_name ?? "—"}</td>
                  <td className={td} dir="ltr">
                    {r.email ?? "—"}
                  </td>
                  <td className={td}>
                    <Badge tone={r.status === "invalid" ? "danger" : r.status === "skipped" ? "neutral" : "success"}>
                      {importRowStatusLabels[r.status]}
                    </Badge>
                  </td>
                  <td className={td}>{r.issues.map((i) => importIssueLabels[i] ?? i).join(tr("، ", ", ")) || "—"}</td>
                </tr>
              ))}
            </Table>
          );
        }}
      </Loading>
    </section>
  );
}

/** Commit and temporary-password actions shared by both kinds of import. */
function useBatchActions(tenantId: string, batch: ImportBatch, onChanged: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);

  async function run(action: () => Promise<string | null>) {
    setBusy(true);
    setNotice(null);
    try {
      const text = await action();
      if (text) setNotice({ tone: "success", text });
      await onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return {
    busy,
    notice,
    commit: () => run(async () => (await api.commitImport(tenantId, batch.id), null)),
    credentials: () =>
      run(async () => {
        save(await api.takeImportCredentials(tenantId, batch.id), "temporary-passwords.csv");
        return tr("فایل رمزهای موقت دریافت شد. آن را امن نگه دارید؛ دوباره قابل دریافت نیست.", "Temporary passwords downloaded. Keep the file safe; it cannot be downloaded again.");
      }),
  };
}

const SUMMARY_COLUMNS = {
  validation: ["valid", "skipped", "invalid"],
  commit: ["created", "linked", "skipped", "invalid"],
} as const;

/** Preview and result of a school setup workbook: counts per sheet, then the rows. */
function SetupDetail({ tenantId, batch, onChanged }: { tenantId: string; batch: ImportBatch; onChanged: () => Promise<void> }) {
  const fetchDetail = useCallback(
    () => api.getImport(tenantId, batch.id),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tenantId, batch.id, batch.status, batch.credentials_available],
  );
  const [detail] = useLoad<ImportBatchDetail>(fetchDetail);
  const { busy, notice, commit, credentials } = useBatchActions(tenantId, batch, onChanged);
  const [onlyProblems, setOnlyProblems] = useState(true);
  const [sheet, setSheet] = useState("");
  const n = (v: number) => toPersianDigits(v);
  const phase = batch.status === "committed" ? "commit" : "validation";
  const counts = batch.summary?.[phase] ?? {};
  const sheets = SETUP_SHEETS.filter((k) => counts[k]);
  const statusTone = (status: ImportRow["status"]) => (status === "invalid" ? "danger" : status === "skipped" ? "neutral" : "success");

  return (
    <section aria-label={tr(`جزئیات ${batch.file_name}`, `Details of ${batch.file_name}`)} className="mt-3 flex flex-col gap-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {batch.error ? <Alert>{importIssueLabels[batch.error] ?? batch.error}</Alert> : null}
      <p>
        {batch.status === "committed"
          ? tr(
              `ثبت انجام شد. ${n(batch.created_accounts)} حساب جدید ساخته شد.`,
              `Committed. ${batch.created_accounts} new accounts were created.`,
            )
          : tr(
              `پیش‌نمایش: ${n(batch.total_rows)} ردیف؛ ${n(batch.valid_rows)} ردیف ثبت می‌شود و ${n(batch.invalid_rows)} ردیف خطا دارد. تا «ثبت» را نزنید چیزی تغییر نکرده است.`,
              `Preview: ${batch.total_rows} rows; ${batch.valid_rows} will be added and ${batch.invalid_rows} have errors. Nothing has changed until you commit.`,
            )}
      </p>
      {sheets.length > 0 ? (
        <Table
          caption={tr("خلاصه هر برگه", "Summary per sheet")}
          head={[tr("برگه", "Sheet"), ...SUMMARY_COLUMNS[phase].map((k) => setupRowStatusLabels[k] ?? k)]}
        >
          {sheets.map((k) => (
            <tr key={k}>
              <td className={td}>{setupSheetLabels[k]}</td>
              {SUMMARY_COLUMNS[phase].map((status) => (
                <td key={status} className={td}>
                  {n(counts[k]?.[status] ?? 0)}
                </td>
              ))}
            </tr>
          ))}
        </Table>
      ) : null}
      <div className="flex flex-wrap items-end gap-3">
        {batch.status === "validated" ? (
          <Button busy={busy} onClick={() => void commit()}>
            {tr(`ثبت ${n(batch.valid_rows)} ردیف`, `Commit ${batch.valid_rows} rows`)}
          </Button>
        ) : null}
        {batch.credentials_available ? (
          <Button busy={busy} onClick={() => void credentials()}>
            {tr("دریافت رمزهای موقت (یک‌بار)", "Download temporary passwords (once)")}
          </Button>
        ) : null}
        <div className="w-48">
          <Select id={`imp-sheet-${batch.id}`} label={tr("برگه", "Sheet")} value={sheet} onChange={(e) => setSheet(e.target.value)}>
            <option value="">{tr("همه برگه‌ها", "All sheets")}</option>
            {sheets.map((k) => (
              <option key={k} value={k}>
                {setupSheetLabels[k]}
              </option>
            ))}
          </Select>
        </div>
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />
          {tr("فقط ردیف‌های دارای خطا", "Only rows with errors")}
        </label>
      </div>
      <Loading state={detail}>
        {(d) => {
          const rows = d.rows.filter((r) => (!sheet || r.sheet === sheet) && (!onlyProblems || r.status === "invalid"));
          return rows.length === 0 ? (
            <p className="text-text-muted">{tr("ردیفی برای نمایش نیست.", "No rows to show.")}</p>
          ) : (
            <Table
              caption={tr(`ردیف‌های ${batch.file_name}`, `Rows of ${batch.file_name}`)}
              head={[tr("برگه", "Sheet"), tr("ردیف", "Row"), tr("شرح", "Item"), tr("نتیجه", "Result"), tr("توضیح", "Notes")]}
            >
              {rows.map((r) => (
                <tr key={`${r.sheet}-${r.row_number}`}>
                  <td className={td}>{r.sheet ? setupSheetLabels[r.sheet] : "—"}</td>
                  <td className={td}>{n(r.row_number)}</td>
                  <td className={td}>{r.display_name ?? "—"}</td>
                  <td className={td}>
                    <Badge tone={statusTone(r.status)}>{setupRowStatusLabels[r.status]}</Badge>
                  </td>
                  <td className={td}>{r.issues.map(importIssueText).join(tr("؛ ", "; ")) || "—"}</td>
                </tr>
              ))}
            </Table>
          );
        }}
      </Loading>
    </section>
  );
}
