"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  api,
  type Child,
  type ChildConsents,
  type ConsentDecision,
  type ConsentRecord,
  type ConsentType,
  type GuardianRelation,
  type GuardianRelationship,
  type VerificationMethod,
} from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import {
  consentStateLabels,
  consentTexts,
  relationStatusLabels,
  relationshipLabels,
  verificationMethodLabels,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Select } from "../ui";
import { PersonPicker } from "./PersonPicker";
import { errorText, Loading, Table, td, useLoad, type Notice } from "./shared";

const statusTone = { pending: "neutral", active: "success", revoked: "danger" } as const;

// --- Staff: link and verify guardians -------------------------------------------------------

export function GuardiansSection({ tenantId, membersVersion }: { tenantId: string; membersVersion: number }) {
  const fetchRelations = useCallback(() => api.listGuardianRelations(tenantId), [tenantId]);
  const [relations, reload] = useLoad<GuardianRelation[]>(fetchRelations);
  const [form, setForm] = useState<{ guardian: string; student: string; relationship: GuardianRelationship }>({
    guardian: "",
    student: "",
    relationship: "mother",
  });
  const [methods, setMethods] = useState<Record<string, VerificationMethod>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [rowBusy, setRowBusy] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setNotice(null);
    if (!form.guardian || !form.student) {
      setNotice({ tone: "danger", text: "ولی و دانش‌آموز را انتخاب کنید." });
      return;
    }
    setBusy(true);
    try {
      await api.createGuardianRelation(tenantId, {
        guardian_user_id: form.guardian,
        student_user_id: form.student,
        relationship: form.relationship,
      });
      setNotice({ tone: "success", text: "رابطه ثبت شد و پس از تأیید مدارک فعال می‌شود." });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function act(r: GuardianRelation, action: "verify" | "revoke") {
    setRowBusy(r.id);
    setNotice(null);
    try {
      if (action === "verify") {
        await api.verifyGuardianRelation(tenantId, r.id, { method: methods[r.id] ?? "in_person_documents" });
        setNotice({ tone: "success", text: `رابطه ${r.guardian_name} و ${r.student_name} تأیید شد.` });
      } else {
        await api.revokeGuardianRelation(tenantId, r.id);
      }
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setRowBusy(null);
    }
  }

  return (
    <Card title="اولیا و دانش‌آموزان">
      <p className="mb-3 text-sm text-text-muted">
        ولی فقط پس از تأیید رابطه (با بررسی مدارک یا سوابق مدرسه) اطلاعات فرزند را می‌بیند. خود مدارک در سامانه ذخیره نمی‌شود.
      </p>
      {notice ? (
        <div className="mb-3">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Loading state={relations} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption="رابطه‌های ولی و دانش‌آموز" head={["ولی", "دانش‌آموز", "نسبت", "وضعیت", "اقدام"]}>
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>{r.guardian_name}</td>
                <td className={td}>{r.student_name}</td>
                <td className={td}>{relationshipLabels[r.relationship] ?? r.relationship}</td>
                <td className={td}>
                  <Badge tone={statusTone[r.status]}>{relationStatusLabels[r.status]}</Badge>
                  {r.verification_method ? (
                    <span className="ms-2 text-xs text-text-muted">{verificationMethodLabels[r.verification_method]}</span>
                  ) : null}
                </td>
                <td className={td}>
                  <div className="flex flex-wrap items-center gap-2">
                    {r.status === "pending" ? (
                      <>
                        <label className="sr-only" htmlFor={`method-${r.id}`}>
                          روش تأیید رابطه {r.guardian_name} و {r.student_name}
                        </label>
                        <select
                          id={`method-${r.id}`}
                          className="max-w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-2 py-1 text-sm"
                          value={methods[r.id] ?? "in_person_documents"}
                          onChange={(e) => setMethods({ ...methods, [r.id]: e.target.value as VerificationMethod })}
                        >
                          {Object.entries(verificationMethodLabels).map(([k, label]) => (
                            <option key={k} value={k}>
                              {label}
                            </option>
                          ))}
                        </select>
                        <Button
                          busy={rowBusy === r.id}
                          onClick={() => void act(r, "verify")}
                          aria-label={`تأیید رابطه ${r.guardian_name} و ${r.student_name}`}
                        >
                          تأیید
                        </Button>
                      </>
                    ) : null}
                    {r.status !== "revoked" ? (
                      <Button
                        variant="ghost"
                        busy={rowBusy === r.id}
                        onClick={() => void act(r, "revoke")}
                        aria-label={`لغو رابطه ${r.guardian_name} و ${r.student_name}`}
                      >
                        لغو
                      </Button>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      <form onSubmit={submit} noValidate aria-label="ثبت رابطه ولی" className="mt-5 grid gap-4 sm:grid-cols-3">
        <PersonPicker
          id="rel-guardian"
          label="ولی"
          tenantId={tenantId}
          role="parent_guardian"
          value={form.guardian}
          onChange={(guardian) => setForm({ ...form, guardian })}
          version={membersVersion}
        />
        <PersonPicker
          id="rel-student"
          label="دانش‌آموز"
          tenantId={tenantId}
          role="student"
          value={form.student}
          onChange={(student) => setForm({ ...form, student })}
          version={membersVersion}
        />
        <Select
          id="rel-kind"
          label="نسبت"
          value={form.relationship}
          onChange={(e) => setForm({ ...form, relationship: e.target.value as GuardianRelationship })}
        >
          {Object.entries(relationshipLabels).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </Select>
        <div className="sm:col-span-3">
          <Button type="submit" busy={busy}>
            ثبت رابطه
          </Button>
        </div>
      </form>
    </Card>
  );
}

// --- Staff: consent history -----------------------------------------------------------------

export function ConsentHistorySection({ tenantId }: { tenantId: string }) {
  const fetchHistory = useCallback(() => api.consentHistory(tenantId), [tenantId]);
  const [history] = useLoad<ConsentRecord[]>(fetchHistory);
  return (
    <Card title="سابقه رضایت‌های اولیا">
      <Loading state={history} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption="سابقه رضایت‌ها" head={["دانش‌آموز", "ولی", "موضوع", "تصمیم", "زمان"]}>
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>{r.student_name}</td>
                <td className={td}>{r.guardian_name}</td>
                <td className={td}>{consentTexts[r.consent_type]?.title ?? r.consent_type}</td>
                <td className={td}>
                  <Badge tone={r.decision === "granted" ? "success" : "danger"}>{consentStateLabels[r.decision]}</Badge>
                </td>
                <td className={td}>{formatJalaliDateTime(r.created_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </Card>
  );
}

// --- Parent view ----------------------------------------------------------------------------

export function ChildrenSection({ tenantId }: { tenantId: string }) {
  const fetchChildren = useCallback(() => api.myChildren(tenantId), [tenantId]);
  const [children] = useLoad<Child[]>(fetchChildren);
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Card title="فرزندان من">
      <Loading state={children} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-col gap-2">
            {list.map((c) => (
              <li key={c.student_user_id} className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{c.display_name}</span>
                  <span className="text-text-muted">{relationshipLabels[c.relationship] ?? c.relationship}</span>
                  <Button
                    variant="ghost"
                    aria-expanded={open === c.student_user_id}
                    onClick={() => setOpen(open === c.student_user_id ? null : c.student_user_id)}
                  >
                    رضایت‌نامه‌ها
                  </Button>
                </div>
                {open === c.student_user_id ? <ChildConsentsPanel tenantId={tenantId} child={c} /> : null}
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </Card>
  );
}

function ChildConsentsPanel({ tenantId, child }: { tenantId: string; child: Child }) {
  const fetchConsents = useCallback(() => api.childConsents(tenantId, child.student_user_id), [tenantId, child.student_user_id]);
  const [state, reload] = useLoad<ChildConsents>(fetchConsents);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);

  async function decide(data: ChildConsents, type: ConsentType, decision: ConsentDecision) {
    setBusy(type);
    setNotice(null);
    try {
      await api.recordConsent(tenantId, child.student_user_id, {
        consent_type: type,
        decision,
        policy_version: data.policy_version,
      });
      setNotice({ tone: "success", text: "تصمیم شما ثبت شد." });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label={`رضایت‌نامه‌های ${child.display_name}`} className="mt-3 flex flex-col gap-3">
      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={state}>
        {(data) => (
          <ul className="flex flex-col gap-3">
            {data.consents.map((c) => {
              const text = consentTexts[c.consent_type];
              return (
                <li key={c.consent_type} className="rounded-[var(--radius-md)] border border-border bg-surface p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-bold">{text?.title ?? c.consent_type}</h3>
                    <Badge tone={c.state === "granted" ? "success" : c.state === "withdrawn" ? "danger" : "neutral"}>
                      {consentStateLabels[c.state]}
                    </Badge>
                  </div>
                  <p className="mt-1 text-text-muted">{text?.body}</p>
                  {c.decided_at ? (
                    <p className="mt-1 text-xs text-text-muted">
                      آخرین تصمیم: {formatJalaliDateTime(c.decided_at)} {c.decided_by_me ? "(توسط شما)" : "(توسط ولی دیگر)"}
                    </p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap gap-2">
                    {c.state !== "granted" ? (
                      <Button
                        busy={busy === c.consent_type}
                        onClick={() => void decide(data, c.consent_type, "granted")}
                        aria-label={`رضایت می‌دهم: ${text?.title ?? c.consent_type}`}
                      >
                        رضایت می‌دهم
                      </Button>
                    ) : null}
                    {c.state !== "withdrawn" ? (
                      <Button
                        variant="ghost"
                        busy={busy === c.consent_type}
                        onClick={() => void decide(data, c.consent_type, "withdrawn")}
                        aria-label={`رضایت نمی‌دهم: ${text?.title ?? c.consent_type}`}
                      >
                        {c.state === "granted" ? "پس گرفتن رضایت" : "رضایت نمی‌دهم"}
                      </Button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Loading>
      {state.kind === "ok" ? (
        <p className="text-xs text-text-muted">نسخه متن رضایت‌نامه: {state.data.policy_version}</p>
      ) : null}
    </section>
  );
}
