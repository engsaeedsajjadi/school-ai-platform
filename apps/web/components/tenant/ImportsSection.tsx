"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { api, type ImportBatch, type ImportBatchDetail, type ImportKind, type School } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { importIssueLabels, importKindLabels, importRowStatusLabels, importStatusLabels } from "@/lib/messages";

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
      setNotice({ tone: "danger", text: "ابتدا یک مدرسه بسازید." });
      return;
    }
    if (!file) {
      setFileError("فایل اکسل را انتخاب کنید.");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      setFileError("فقط فایل ‎.xlsx‎ پذیرفته می‌شود.");
      return;
    }
    setFileError(undefined);
    setBusy(true);
    try {
      const batch = await api.uploadImport(tenantId, { kind, schoolId: school, file });
      setNotice({ tone: "success", text: "فایل دریافت شد و در حال بررسی است." });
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

  async function template() {
    try {
      save(await api.importTemplate(tenantId, kind), kind === "students" ? "students-template.xlsx" : "teachers-template.xlsx");
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    }
  }

  const schoolName = (id: string) => schools.find((s) => s.id === id)?.name ?? "—";

  return (
    <Card title="ورود گروهی از اکسل">
      <p className="mb-4 text-sm text-text-muted">
        فایل اکسل با ستون‌های «نام و نام خانوادگی»، «ایمیل» و (اختیاری) «تلفن همراه». ابتدا همه ردیف‌ها بررسی می‌شود و پس
        از تأیید شما حساب‌ها ساخته می‌شوند. برای حساب‌های جدید رمز موقت ساخته می‌شود که فقط یک بار و تا ۲۴ ساعت قابل
        دریافت است و در اولین ورود باید عوض شود.
      </p>
      <form onSubmit={upload} noValidate aria-label="بارگذاری فایل اکسل" className="grid gap-4 sm:grid-cols-3">
        {notice ? (
          <div className="sm:col-span-3">
            <Alert tone={notice.tone}>{notice.text}</Alert>
          </div>
        ) : null}
        <Select id="imp-kind" label="نوع" value={kind} onChange={(e) => setKind(e.target.value as ImportKind)}>
          {Object.entries(importKindLabels).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </Select>
        <Select id="imp-school" label="مدرسه" value={schoolId || schools[0]?.id || ""} onChange={(e) => setSchoolId(e.target.value)}>
          {schools.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="imp-file" className="text-sm font-medium">
            فایل اکسل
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
            بارگذاری و بررسی
          </Button>
          <Button type="button" variant="ghost" onClick={() => void template()}>
            دریافت فایل نمونه
          </Button>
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
                      جزئیات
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

function ImportDetail({ tenantId, batch, onChanged }: { tenantId: string; batch: ImportBatch; onChanged: () => Promise<void> }) {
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
      setNotice({ tone: "success", text: "فایل رمزهای موقت دریافت شد. آن را امن نگه دارید؛ دوباره قابل دریافت نیست." });
      await onChanged();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const n = (v: number) => toPersianDigits(v);
  return (
    <section aria-label={`جزئیات ${batch.file_name}`} className="mt-3 flex flex-col gap-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      {batch.error ? <Alert>{importIssueLabels[batch.error] ?? batch.error}</Alert> : null}
      <p>
        {batch.status === "committed"
          ? `${n(batch.created_accounts)} حساب جدید ساخته شد و ${n(batch.linked_accounts)} حساب موجود عضو شد.`
          : `${n(batch.total_rows)} ردیف: ${n(batch.valid_rows)} معتبر، ${n(batch.invalid_rows)} نامعتبر.`}
      </p>
      <div className="flex flex-wrap gap-2">
        {batch.status === "validated" ? (
          <Button busy={busy} onClick={() => void commit()}>
            ثبت {n(batch.valid_rows)} ردیف معتبر
          </Button>
        ) : null}
        {batch.credentials_available ? (
          <Button busy={busy} onClick={() => void credentials()}>
            دریافت رمزهای موقت (یک‌بار)
          </Button>
        ) : null}
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />
          فقط ردیف‌های دارای ایراد
        </label>
      </div>
      <Loading state={detail}>
        {(d) => {
          const rows = onlyProblems ? d.rows.filter((r) => r.issues.length > 0 || r.status === "invalid") : d.rows;
          return rows.length === 0 ? (
            <p className="text-text-muted">ردیفی برای نمایش نیست.</p>
          ) : (
            <Table caption={`ردیف‌های ${batch.file_name}`} head={["ردیف", "نام", "ایمیل", "وضعیت", "توضیح"]}>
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
                  <td className={td}>{r.issues.map((i) => importIssueLabels[i] ?? i).join("، ") || "—"}</td>
                </tr>
              ))}
            </Table>
          );
        }}
      </Loading>
    </section>
  );
}
