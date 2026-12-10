"use client";

import {
  useCallback,
  useEffect,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";

import {
  api,
  ApiError,
  type Child,
  type GuardianRelation,
  type GuardianRelationship,
  type Member,
  type MemberInput,
  type MemberPage,
  type School,
  type SchoolInput,
  type SupportGrant,
  type SupportGrantInput,
  type TenantAccess,
} from "@/lib/api";
import {
  formatJalaliDate,
  formatJalaliDateTime,
  toPersianDigits,
} from "@/lib/date";
import {
  messageFor,
  relationshipLabels,
  roleLabels,
  schoolScopedRoles,
  tenantRoles,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import {
  assignableSchools,
  validateMember,
  validateSchool,
  validateSupportGrant,
  type Errors,
} from "./forms";
import { PersonPicker } from "./PersonPicker";

type Load<T> =
  | { kind: "loading" }
  | { kind: "error"; msg: string }
  | { kind: "ok"; data: T };
type Notice = { tone: "danger" | "success"; text: string } | null;

const errorText = (err: unknown) =>
  messageFor(err instanceof ApiError ? err.code : "internal_error");

/** Load data with a reload function; state is only set from promise callbacks. */
function useLoad<T>(fetcher: () => Promise<T>): [Load<T>, () => Promise<void>] {
  const [state, setState] = useState<Load<T>>({ kind: "loading" });
  const reload = useCallback(
    () =>
      fetcher().then(
        (data) => setState({ kind: "ok", data }),
        (err: unknown) => setState({ kind: "error", msg: errorText(err) }),
      ),
    [fetcher],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return [state, reload];
}

function Loading<T>({
  state,
  empty,
  children,
}: {
  state: Load<T>;
  empty?: (d: T) => boolean;
  children: (d: T) => React.ReactNode;
}) {
  if (state.kind === "loading")
    return <p className="text-sm text-text-muted">در حال بارگذاری…</p>;
  if (state.kind === "error") return <Alert>{state.msg}</Alert>;
  if (empty?.(state.data))
    return <p className="text-sm text-text-muted">موردی ثبت نشده است.</p>;
  return <>{children(state.data)}</>;
}

function Table({
  caption,
  head,
  children,
}: {
  caption: string;
  head: string[];
  children: React.ReactNode;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-start text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-text-muted">
          <tr>
            {head.map((h) => (
              <th
                key={h}
                scope="col"
                className="px-2 py-2 text-start font-medium whitespace-nowrap"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

const PAGE_SIZE = 50;

const td = "border-t border-border px-2 py-2 align-middle";

export function TenantWorkspace({ tenantId }: { tenantId: string }) {
  const fetchAccess = useCallback(() => api.tenantAccess(tenantId), [tenantId]);
  const [access] = useLoad(fetchAccess);
  // Shared by the schools list and the member form, so a new school is offered at once.
  const fetchSchools = useCallback(() => api.listSchools(tenantId), [tenantId]);
  const [schools, reloadSchools] = useLoad<School[]>(fetchSchools);
  // Bumped when members change, so people pickers elsewhere refetch.
  const [membersVersion, setMembersVersion] = useState(0);

  if (access.kind !== "ok") {
    return (
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Loading state={access}>{() => null}</Loading>
      </main>
    );
  }
  const a = access.data;
  const can = (p: string) => a.permissions.includes(p);

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-5 px-4 py-6">
      <div>
        <h1 className="text-xl font-extrabold">{a.tenant.name}</h1>
        <p className="mt-1 text-sm text-text-muted">
          نقش شما: {a.roles.map((r) => roleLabels[r] ?? r).join("، ") || "—"}
        </p>
      </div>
      {a.via_support_grant ? (
        <Alert>
          شما با دسترسی موقت پشتیبانی وارد این فضا شده‌اید. همه بازدیدها ثبت
          می‌شود و فقط امکان مشاهده دارید.
        </Alert>
      ) : null}
      {can("guardian.children.read") ? (
        <ChildrenSection tenantId={tenantId} />
      ) : null}
      <SchoolsSection
        tenantId={tenantId}
        schools={schools}
        reload={reloadSchools}
        canManage={can("tenant.schools.manage")}
      />
      {can("tenant.members.read") ? (
        <MembersSection
          tenantId={tenantId}
          access={a}
          schools={schools.kind === "ok" ? schools.data : []}
          canManage={can("tenant.members.manage")}
          onChanged={() => setMembersVersion((v) => v + 1)}
        />
      ) : null}
      {can("tenant.guardians.manage") ? (
        <GuardiansSection tenantId={tenantId} membersVersion={membersVersion} />
      ) : null}
      {can("tenant.support.grant") ? (
        <SupportSection tenantId={tenantId} />
      ) : null}
    </main>
  );
}

// --- Schools --------------------------------------------------------------------------------

function SchoolsSection({
  tenantId,
  schools,
  reload,
  canManage,
}: {
  tenantId: string;
  schools: Load<School[]>;
  reload: () => Promise<void>;
  canManage: boolean;
}) {
  const empty: SchoolInput = { name: "", code: "", timezone: "Asia/Tehran" };
  const [form, setForm] = useState<SchoolInput>(empty);
  const [errors, setErrors] = useState<Errors<SchoolInput>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateSchool(form);
    setErrors(v);
    setNotice(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const s = await api.createSchool(tenantId, form);
      setNotice({ tone: "success", text: `مدرسه «${s.name}» ساخته شد.` });
      setForm(empty);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="مدارس">
      <Loading state={schools} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption="فهرست مدارس"
            head={["نام", "شناسه", "منطقه زمانی", "تاریخ ایجاد"]}
          >
            {list.map((s) => (
              <tr key={s.id}>
                <td className={td}>{s.name}</td>
                <td className={td} dir="ltr">
                  {s.code}
                </td>
                <td className={td} dir="ltr">
                  {s.timezone}
                </td>
                <td className={td}>{formatJalaliDate(s.created_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage ? (
        <form
          onSubmit={submit}
          noValidate
          aria-label="افزودن مدرسه"
          className="mt-5 grid gap-4 sm:grid-cols-3"
        >
          {notice ? (
            <div className="sm:col-span-3">
              <Alert tone={notice.tone}>{notice.text}</Alert>
            </div>
          ) : null}
          <Field
            id="school-name"
            label="نام مدرسه"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            error={errors.name}
          />
          <Field
            id="school-code"
            label="شناسه مدرسه (لاتین)"
            dir="ltr"
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
            error={errors.code}
          />
          <Field
            id="school-tz"
            label="منطقه زمانی"
            dir="ltr"
            value={form.timezone}
            onChange={(e) => setForm({ ...form, timezone: e.target.value })}
            error={errors.timezone}
          />
          <div className="sm:col-span-3">
            <Button type="submit" busy={busy}>
              افزودن مدرسه
            </Button>
          </div>
        </form>
      ) : null}
    </Card>
  );
}

// --- Members --------------------------------------------------------------------------------

function MembersSection({
  tenantId,
  access,
  schools: schoolList,
  canManage,
  onChanged,
}: {
  tenantId: string;
  access: TenantAccess;
  schools: School[];
  canManage: boolean;
  onChanged: () => void;
}) {
  const [offset, setOffset] = useState(0);
  const fetchMembers = useCallback(
    () => api.listMembers(tenantId, PAGE_SIZE, offset),
    [tenantId, offset],
  );
  const [members, reloadPage] = useLoad<MemberPage>(fetchMembers);
  const reload = async () => {
    await reloadPage();
    onChanged();
  };
  const schoolName = (id: string | null) =>
    id ? (schoolList.find((s) => s.id === id)?.name ?? "—") : "همه مدارس";
  // Tenant-wide admins may assign any school; school admins only their own. The API derives
  // this from the effective permission scope, so an owner who also teaches somewhere keeps all.
  const assignable = assignableSchools(access, schoolList);
  const empty: MemberInput = {
    email: "",
    display_name: "",
    role: "teacher",
    school_id: null,
    initial_password: "",
  };
  const [form, setForm] = useState<MemberInput>(empty);
  const [errors, setErrors] = useState<Errors<MemberInput>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [rowBusy, setRowBusy] = useState<string | null>(null);

  const set =
    (key: keyof MemberInput) =>
    (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setForm((f) => ({
        ...f,
        [key]: e.target.value || (key === "school_id" ? null : ""),
      }));

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const input = {
      ...form,
      school_id: form.school_id || null,
      initial_password: form.initial_password || null,
    };
    const v = validateMember(input);
    setErrors(v);
    setNotice(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const res = await api.addMember(tenantId, input);
      setNotice({
        tone: "success",
        text: res.user_created
          ? `«${res.member.display_name}» با نقش ${roleLabels[res.member.role] ?? res.member.role} اضافه شد.`
          : `نقش ${roleLabels[res.member.role] ?? res.member.role} به حساب موجود «${res.member.display_name}» داده شد.`,
      });
      setForm(empty);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function toggle(m: Member) {
    setRowBusy(m.membership_id);
    setNotice(null);
    try {
      await api.setMemberStatus(
        tenantId,
        m.membership_id,
        m.status === "active" ? "suspended" : "active",
      );
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setRowBusy(null);
    }
  }

  return (
    <Card title="اعضا">
      {notice && !canManage ? (
        <Alert tone={notice.tone}>{notice.text}</Alert>
      ) : null}
      <Loading state={members} empty={(d) => d.items.length === 0}>
        {(page) => (
          <>
            <Table
              caption="فهرست اعضا"
              head={[
                "نام",
                "ایمیل",
                "نقش",
                "مدرسه",
                "وضعیت",
                ...(canManage ? ["اقدام"] : []),
              ]}
            >
              {page.items.map((m) => (
                <tr key={m.membership_id}>
                  <td className={td}>{m.display_name}</td>
                  <td className={td} dir="ltr">
                    {m.email}
                  </td>
                  <td className={td}>{roleLabels[m.role] ?? m.role}</td>
                  <td className={td}>{schoolName(m.school_id)}</td>
                  <td className={td}>
                    <Badge tone={m.status === "active" ? "success" : "danger"}>
                      {m.status === "active" ? "فعال" : "تعلیق"}
                    </Badge>
                  </td>
                  {canManage ? (
                    <td className={td}>
                      <Button
                        variant="ghost"
                        busy={rowBusy === m.membership_id}
                        onClick={() => void toggle(m)}
                        aria-label={`${m.status === "active" ? "تعلیق" : "فعال‌سازی"} ${m.display_name} (${roleLabels[m.role] ?? m.role})`}
                      >
                        {m.status === "active" ? "تعلیق" : "فعال‌سازی"}
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </Table>
            <nav
              aria-label="صفحه‌بندی اعضا"
              className="mt-2 flex flex-wrap items-center gap-3 text-xs text-text-muted"
            >
              <span>
                {page.total === 0
                  ? "—"
                  : `${toPersianDigits(page.offset + 1)} تا ${toPersianDigits(page.offset + page.items.length)} از ${toPersianDigits(page.total)} عضو`}
              </span>
              {page.total > PAGE_SIZE ? (
                <>
                  <Button
                    variant="ghost"
                    disabled={page.offset === 0}
                    onClick={() =>
                      setOffset(Math.max(0, page.offset - PAGE_SIZE))
                    }
                  >
                    صفحه قبل
                  </Button>
                  <Button
                    variant="ghost"
                    disabled={page.offset + page.items.length >= page.total}
                    onClick={() => setOffset(page.offset + PAGE_SIZE)}
                  >
                    صفحه بعد
                  </Button>
                </>
              ) : null}
            </nav>
          </>
        )}
      </Loading>
      {canManage ? (
        <form
          onSubmit={submit}
          noValidate
          aria-label="افزودن عضو"
          className="mt-5 grid gap-4 sm:grid-cols-2"
        >
          {notice ? (
            <div className="sm:col-span-2">
              <Alert tone={notice.tone}>{notice.text}</Alert>
            </div>
          ) : null}
          <Field
            id="member-name"
            label="نام و نام خانوادگی"
            value={form.display_name}
            onChange={set("display_name")}
            error={errors.display_name}
          />
          <Field
            id="member-email"
            label="ایمیل عضو"
            type="email"
            dir="ltr"
            value={form.email}
            onChange={set("email")}
            error={errors.email}
          />
          <Select
            id="member-role"
            label="نقش"
            value={form.role}
            onChange={set("role")}
            error={errors.role}
          >
            {tenantRoles.map((r) => (
              <option key={r} value={r}>
                {roleLabels[r] ?? r}
              </option>
            ))}
          </Select>
          <Select
            id="member-school"
            label="مدرسه"
            value={form.school_id ?? ""}
            onChange={set("school_id")}
            error={errors.school_id}
          >
            <option value="">
              {schoolScopedRoles.has(form.role)
                ? "انتخاب کنید"
                : "همه مدارس / بدون مدرسه"}
            </option>
            {assignable.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <Field
            id="member-password"
            label="رمز اولیه"
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={form.initial_password ?? ""}
            onChange={set("initial_password")}
            error={errors.initial_password}
            hint="برای حساب جدید لازم است؛ اگر ایمیل قبلاً ثبت شده باشد، رمز آن تغییر نمی‌کند."
          />
          <div className="sm:col-span-2">
            <Button type="submit" busy={busy}>
              افزودن عضو
            </Button>
          </div>
        </form>
      ) : null}
    </Card>
  );
}

// --- Guardians ------------------------------------------------------------------------------

function GuardiansSection({
  tenantId,
  membersVersion,
}: {
  tenantId: string;
  membersVersion: number;
}) {
  const fetchRelations = useCallback(
    () => api.listGuardianRelations(tenantId),
    [tenantId],
  );
  const [relations, reload] = useLoad<GuardianRelation[]>(fetchRelations);
  const [form, setForm] = useState<{
    guardian: string;
    student: string;
    relationship: GuardianRelationship;
  }>({
    guardian: "",
    student: "",
    relationship: "mother",
  });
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
      setNotice({ tone: "success", text: "رابطه ولی و دانش‌آموز ثبت شد." });
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function revoke(r: GuardianRelation) {
    setRowBusy(r.id);
    try {
      await api.revokeGuardianRelation(tenantId, r.id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setRowBusy(null);
    }
  }

  return (
    <Card title="اولیا و دانش‌آموزان">
      <Loading state={relations} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption="رابطه‌های ولی و دانش‌آموز"
            head={["ولی", "دانش‌آموز", "نسبت", "وضعیت", "اقدام"]}
          >
            {list.map((r) => (
              <tr key={r.id}>
                <td className={td}>{r.guardian_name}</td>
                <td className={td}>{r.student_name}</td>
                <td className={td}>
                  {relationshipLabels[r.relationship] ?? r.relationship}
                </td>
                <td className={td}>
                  <Badge tone={r.status === "active" ? "success" : "danger"}>
                    {r.status === "active" ? "فعال" : "لغوشده"}
                  </Badge>
                </td>
                <td className={td}>
                  {r.status === "active" ? (
                    <Button
                      variant="ghost"
                      busy={rowBusy === r.id}
                      onClick={() => void revoke(r)}
                      aria-label={`لغو رابطه ${r.guardian_name} و ${r.student_name}`}
                    >
                      لغو
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      <form
        onSubmit={submit}
        noValidate
        aria-label="ثبت رابطه ولی"
        className="mt-5 grid gap-4 sm:grid-cols-3"
      >
        {notice ? (
          <div className="sm:col-span-3">
            <Alert tone={notice.tone}>{notice.text}</Alert>
          </div>
        ) : null}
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
          onChange={(e) =>
            setForm({
              ...form,
              relationship: e.target.value as GuardianRelationship,
            })
          }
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

// --- Parent view ----------------------------------------------------------------------------

function ChildrenSection({ tenantId }: { tenantId: string }) {
  const fetchChildren = useCallback(() => api.myChildren(tenantId), [tenantId]);
  const [children] = useLoad<Child[]>(fetchChildren);
  return (
    <Card title="فرزندان من">
      <Loading state={children} empty={(d) => d.length === 0}>
        {(list) => (
          <ul className="flex flex-col gap-2">
            {list.map((c) => (
              <li
                key={c.student_user_id}
                className="flex items-center justify-between rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm"
              >
                <span className="font-medium">{c.display_name}</span>
                <span className="text-text-muted">
                  {relationshipLabels[c.relationship] ?? c.relationship}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </Card>
  );
}

// --- Support access -------------------------------------------------------------------------

function SupportSection({ tenantId }: { tenantId: string }) {
  const fetchGrants = useCallback(
    () => api.listSupportGrants(tenantId),
    [tenantId],
  );
  const [grants, reload] = useLoad<SupportGrant[]>(fetchGrants);
  const empty: SupportGrantInput = {
    support_user_email: "",
    reason: "",
    duration_hours: 4,
  };
  const [form, setForm] = useState<SupportGrantInput>(empty);
  const [errors, setErrors] = useState<Errors<SupportGrantInput>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [rowBusy, setRowBusy] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = validateSupportGrant(form);
    setErrors(v);
    setNotice(null);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const g = await api.createSupportGrant(tenantId, form);
      setNotice({
        tone: "success",
        text: `دسترسی موقت تا ${formatJalaliDateTime(g.expires_at)} داده شد.`,
      });
      setForm(empty);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function revoke(g: SupportGrant) {
    setRowBusy(g.id);
    try {
      await api.revokeSupportGrant(tenantId, g.id);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setRowBusy(null);
    }
  }

  return (
    <Card title="دسترسی موقت پشتیبانی">
      <p className="mb-4 text-sm text-text-muted">
        کارشناس پشتیبانی پلتفرم بدون اجازه شما به داده‌های این فضا دسترسی ندارد.
        با این فرم دسترسی فقط‌خواندنی و زمان‌دار می‌دهید؛ هر استفاده در گزارش
        ممیزی ثبت می‌شود.
      </p>
      <Loading state={grants} empty={(d) => d.length === 0}>
        {(list) => (
          <Table
            caption="دسترسی‌های پشتیبانی"
            head={["کارشناس", "دلیل", "پایان", "وضعیت", "اقدام"]}
          >
            {list.map((g) => (
              <tr key={g.id}>
                <td className={td} dir="ltr">
                  {g.support_user_email}
                </td>
                <td className={td}>{g.reason}</td>
                <td className={td}>{formatJalaliDateTime(g.expires_at)}</td>
                <td className={td}>
                  <Badge tone={g.active ? "success" : "neutral"}>
                    {g.active ? "فعال" : g.revoked_at ? "لغوشده" : "منقضی"}
                  </Badge>
                </td>
                <td className={td}>
                  {g.active ? (
                    <Button
                      variant="ghost"
                      busy={rowBusy === g.id}
                      onClick={() => void revoke(g)}
                      aria-label={`لغو دسترسی ${g.support_user_email}`}
                    >
                      لغو
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      <form
        onSubmit={submit}
        noValidate
        aria-label="دادن دسترسی پشتیبانی"
        className="mt-5 grid gap-4 sm:grid-cols-2"
      >
        {notice ? (
          <div className="sm:col-span-2">
            <Alert tone={notice.tone}>{notice.text}</Alert>
          </div>
        ) : null}
        <Field
          id="grant-email"
          label="ایمیل کارشناس پشتیبانی"
          type="email"
          dir="ltr"
          value={form.support_user_email}
          onChange={(e) =>
            setForm({ ...form, support_user_email: e.target.value })
          }
          error={errors.support_user_email}
        />
        <Field
          id="grant-hours"
          label="مدت (ساعت)"
          type="number"
          inputMode="numeric"
          min={1}
          max={72}
          dir="ltr"
          value={String(form.duration_hours)}
          onChange={(e) =>
            setForm({ ...form, duration_hours: Number(e.target.value) })
          }
          error={errors.duration_hours}
        />
        <div className="sm:col-span-2">
          <Field
            id="grant-reason"
            label="دلیل"
            value={form.reason}
            onChange={(e) => setForm({ ...form, reason: e.target.value })}
            error={errors.reason}
            hint="مثال: بررسی مشکل ورود معلمان، تیکت ۱۲۳"
          />
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" busy={busy}>
            دادن دسترسی
          </Button>
        </div>
      </form>
    </Card>
  );
}
