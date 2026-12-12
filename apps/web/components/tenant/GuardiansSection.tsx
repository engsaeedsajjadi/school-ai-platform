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
import { tr } from "@/lib/i18n";
import {
  consentStateLabels,
  consentTexts,
  relationStatusLabels,
  relationshipLabels,
  verificationMethodLabels,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Select } from "../ui";
import { ChildPortal } from "./ParentPortal";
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
      setNotice({ tone: "danger", text: tr("ولی و دانش‌آموز را انتخاب کنید.", "Choose the guardian and the student.") });
      return;
    }
    setBusy(true);
    try {
      await api.createGuardianRelation(tenantId, {
        guardian_user_id: form.guardian,
        student_user_id: form.student,
        relationship: form.relationship,
      });
      setNotice({ tone: "success", text: tr("رابطه ثبت شد و پس از تأیید مدارک فعال می‌شود.", "Link recorded; it becomes active once documents are verified.") });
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
        setNotice({ tone: "success", text: tr(`رابطه ${r.guardian_name} و ${r.student_name} تأیید شد.`, `Link between ${r.guardian_name} and ${r.student_name} verified.`) });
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
    <Card title={tr("اولیا و دانش‌آموزان", "Guardians and students")}>
      <p className="mb-3 text-sm text-text-muted">
        {tr(
          "ولی فقط پس از تأیید رابطه (با بررسی مدارک یا سوابق مدرسه) اطلاعات فرزند را می‌بیند. خود مدارک در سامانه ذخیره نمی‌شود.",
          "A guardian sees the child's information only after the link is verified (by checking documents or school records). The documents themselves are not stored.",
        )}
      </p>
      {notice ? (
        <div className="mb-3">
          <Alert tone={notice.tone}>{notice.text}</Alert>
        </div>
      ) : null}
      <Loading state={relations} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("رابطه‌های ولی و دانش‌آموز", "Guardian–student links")} head={[tr("ولی", "Guardian"), tr("دانش‌آموز", "Student"), tr("نسبت", "Relationship"), tr("وضعیت", "Status"), tr("اقدام", "Action")]}>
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
                          {tr(
                            `روش تأیید رابطه ${r.guardian_name} و ${r.student_name}`,
                            `Verification method for ${r.guardian_name} and ${r.student_name}`,
                          )}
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
                          aria-label={tr(`تأیید رابطه ${r.guardian_name} و ${r.student_name}`, `Verify link between ${r.guardian_name} and ${r.student_name}`)}
                        >
                          {tr("تأیید", "Verify")}
                        </Button>
                      </>
                    ) : null}
                    {r.status !== "revoked" ? (
                      <Button
                        variant="ghost"
                        busy={rowBusy === r.id}
                        onClick={() => void act(r, "revoke")}
                        aria-label={tr(`لغو رابطه ${r.guardian_name} و ${r.student_name}`, `Revoke link between ${r.guardian_name} and ${r.student_name}`)}
                      >
                        {tr("لغو", "Revoke")}
                      </Button>
                    ) : null}
                  </div>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      <form onSubmit={submit} noValidate aria-label={tr("ثبت رابطه ولی", "Record guardian link")} className="mt-5 grid gap-4 sm:grid-cols-3">
        <PersonPicker
          id="rel-guardian"
          label={tr("ولی", "Guardian")}
          tenantId={tenantId}
          role="parent_guardian"
          value={form.guardian}
          onChange={(guardian) => setForm({ ...form, guardian })}
          version={membersVersion}
        />
        <PersonPicker
          id="rel-student"
          label={tr("دانش‌آموز", "Student")}
          tenantId={tenantId}
          role="student"
          value={form.student}
          onChange={(student) => setForm({ ...form, student })}
          version={membersVersion}
        />
        <Select
          id="rel-kind"
          label={tr("نسبت", "Relationship")}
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
            {tr("ثبت رابطه", "Record link")}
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
    <Card title={tr("سابقه رضایت‌های اولیا", "Guardian consent history")}>
      <Loading state={history} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("سابقه رضایت‌ها", "Consent history")} head={[tr("دانش‌آموز", "Student"), tr("ولی", "Guardian"), tr("موضوع", "Subject"), tr("تصمیم", "Decision"), tr("زمان", "Time")]}>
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
  // One panel open at a time: a child's consents, or their school record (phase 8).
  const [open, setOpen] = useState<{ id: string; panel: "consents" | "record" } | null>(null);
  const toggle = (id: string, panel: "consents" | "record") =>
    setOpen(open?.id === id && open.panel === panel ? null : { id, panel });
  return (
    <Card id="children" title={tr("فرزندان من", "My children")}>
      <Loading state={children} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-col gap-2">
            {list.map((c) => (
              <li key={c.student_user_id} className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{c.display_name}</span>
                  <span className="text-text-muted">{relationshipLabels[c.relationship] ?? c.relationship}</span>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="ghost"
                      aria-expanded={open?.id === c.student_user_id && open.panel === "record"}
                      onClick={() => toggle(c.student_user_id, "record")}
                    >
                      {tr("پرونده تحصیلی", "School record")}
                    </Button>
                    <Button
                      variant="ghost"
                      aria-expanded={open?.id === c.student_user_id && open.panel === "consents"}
                      onClick={() => toggle(c.student_user_id, "consents")}
                    >
                      {tr("رضایت‌نامه‌ها", "Consents")}
                    </Button>
                  </div>
                </div>
                {open?.id === c.student_user_id && open.panel === "consents" ? <ChildConsentsPanel tenantId={tenantId} child={c} /> : null}
                {open?.id === c.student_user_id && open.panel === "record" ? <ChildPortal tenantId={tenantId} child={c} /> : null}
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
      setNotice({ tone: "success", text: tr("تصمیم شما ثبت شد.", "Your decision was recorded.") });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-label={tr(`رضایت‌نامه‌های ${child.display_name}`, `Consents for ${child.display_name}`)} className="mt-3 flex flex-col gap-3">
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
                      {tr("آخرین تصمیم:", "Last decision:")} {formatJalaliDateTime(c.decided_at)}{" "}
                      {c.decided_by_me ? tr("(توسط شما)", "(by you)") : tr("(توسط ولی دیگر)", "(by another guardian)")}
                    </p>
                  ) : null}
                  <div className="mt-2 flex flex-wrap gap-2">
                    {c.state !== "granted" ? (
                      <Button
                        busy={busy === c.consent_type}
                        onClick={() => void decide(data, c.consent_type, "granted")}
                        aria-label={tr(`رضایت می‌دهم: ${text?.title ?? c.consent_type}`, `I consent: ${text?.title ?? c.consent_type}`)}
                      >
                        {tr("رضایت می‌دهم", "I consent")}
                      </Button>
                    ) : null}
                    {c.state !== "withdrawn" ? (
                      <Button
                        variant="ghost"
                        busy={busy === c.consent_type}
                        onClick={() => void decide(data, c.consent_type, "withdrawn")}
                        aria-label={tr(`رضایت نمی‌دهم: ${text?.title ?? c.consent_type}`, `I do not consent: ${text?.title ?? c.consent_type}`)}
                      >
                        {c.state === "granted" ? tr("پس گرفتن رضایت", "Withdraw consent") : tr("رضایت نمی‌دهم", "I do not consent")}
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
        <p className="text-xs text-text-muted">
          {tr("نسخه متن رضایت‌نامه:", "Consent text version:")} {state.data.policy_version}
        </p>
      ) : null}
    </section>
  );
}
