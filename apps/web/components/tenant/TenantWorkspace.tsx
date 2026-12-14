"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";

import {
  academics,
  api,
  type Member,
  type MemberInput,
  type MemberPage,
  type Region,
  type School,
  type SchoolInput,
  type SupportGrant,
  type SupportGrantInput,
  type TenantAccess,
} from "@/lib/api";
import { branding, brandStyle, type Branding } from "@/lib/branding";
import { formatJalaliDate, formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  regionKindLabels,
  regionScopedRoles,
  roleLabels,
  schoolScopedRoles,
  tenantRoles,
} from "@/lib/messages";

import { Alert, Badge, Button, Card, Field, Select } from "../ui";
import { assignableSchools, validateMember, validateSchool, validateSupportGrant, type Errors } from "./forms";
import { AIAdminSection } from "./AIAdminSection";
import { BrandHeader, BrandingSection } from "./BrandingSection";
import { AIAssistantSection } from "./AIAssistantSection";
import { AITutorSection } from "./AITutorSection";
import { AcademicsSection } from "./AcademicsSection";
import { AssignmentsSection } from "./AssignmentsSection";
import { ExamsSection } from "./ExamsSection";
import { LearningInsightsSection, MyLearningSection } from "./LearningSection";
import { LiveSection } from "./LiveSection";
import { MyLiveSection } from "./MyLiveSection";
import { ContentSection } from "./ContentSection";
import { MyAssignmentsSection } from "./MyAssignmentsSection";
import { MyExamsSection } from "./MyExamsSection";
import { ChildrenSection, ConsentHistorySection, GuardiansSection } from "./GuardiansSection";
import { ImportsSection } from "./ImportsSection";
import { AttendanceSection, MyAttendanceSection } from "./AttendanceSection";
import { BroadcastsSection } from "./BroadcastsSection";
import { NotificationAdminSection } from "./NotificationAdminSection";
import { InboxSection, NotificationBell, NotificationSettingsSection } from "./NotificationsSection";
import { ConversationsSection, LinkReviewSection, MyLinkRequestsSection } from "./ParentPortal";
import { MyTimetableSection, PlanningSection } from "./PlanningSection";
import { ProfilePanel } from "./ProfilePanel";
import { ReportsSection } from "./ReportsSection";
import { CounselingSection, SafeguardingQueueSection, SafetyReportSection } from "./SafeguardingSection";
import { MyClassesSection, RegionsSection } from "./RegionsSection";
import { PrivacySection } from "./PrivacySection";
import { SectionIndex } from "./SectionIndex";
import { TransfersSection } from "./TransfersSection";
import { errorText, Loading, Table, td, useLoad, type Load, type Notice } from "./shared";

const PAGE_SIZE = 50;

/** Anchors a notification may link to that a role does not have, and where to go instead. */
const HASH_FALLBACK: Record<string, string> = { children: "my-attendance" };

/**
 * Notification links point at `/t/{tenant}#section`. Sections render only after the access
 * check loads, so the browser's own jump finds nothing; scroll once the section exists.
 */
function useHashScroll(ready: boolean) {
  useEffect(() => {
    if (!ready) return;
    const go = () => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      if (!id) return;
      let tries = 0;
      const tick = () => {
        const el = document.getElementById(id) ?? (HASH_FALLBACK[id] ? document.getElementById(HASH_FALLBACK[id]) : null);
        if (el) {
          el.scrollIntoView({ block: "start" });
          if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
          el.focus({ preventScroll: true });
        } else if (tries++ < 20) {
          window.setTimeout(tick, 150);
        }
      };
      tick();
    };
    go();
    window.addEventListener("hashchange", go);
    return () => window.removeEventListener("hashchange", go);
  }, [ready]);
}

export function TenantWorkspace({ tenantId }: { tenantId: string }) {
  const fetchAccess = useCallback(() => api.tenantAccess(tenantId), [tenantId]);
  const [access] = useLoad(fetchAccess);
  // Shared by the schools list and the member form, so a new school is offered at once.
  const fetchSchools = useCallback(() => api.listSchools(tenantId), [tenantId]);
  const [schools, reloadSchools] = useLoad<School[]>(fetchSchools);
  const fetchRegions = useCallback(() => academics.listRegions(tenantId), [tenantId]);
  const [regions, reloadRegions] = useLoad<Region[]>(fetchRegions);
  // Bumped whenever members change, so every people picker (guardians, enrollment, teachers)
  // refetches and offers a person added in another section at once.
  const [membersVersion, setMembersVersion] = useState(0);
  const [importsVersion, setImportsVersion] = useState(0);
  // Bumped when the inbox changes, so the bell's unread count follows at once.
  const [inboxVersion, setInboxVersion] = useState(0);
  useHashScroll(access.kind === "ok");
  // A member of one school sees that school's branding; everyone else the organization's.
  const brandSchool = access.kind === "ok" && access.data.school_ids.length === 1 ? access.data.school_ids[0] : null;
  const fetchBrand = useCallback(() => branding.get(tenantId, brandSchool).catch(() => null), [tenantId, brandSchool]);
  const [brandState, reloadBrand] = useLoad<Branding | null>(fetchBrand);
  const brand = brandState.kind === "ok" ? brandState.data : null;

  if (access.kind !== "ok") {
    return (
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Loading state={access}>{() => null}</Loading>
      </main>
    );
  }
  const a = access.data;
  const can = (p: string) => a.permissions.includes(p);
  const schoolList = schools.kind === "ok" ? schools.data : [];
  const brandTenantWide = a.roles.some((r) => r === "organization_owner" || r === "organization_admin");

  return (
    <main
      className={`mx-auto flex max-w-5xl flex-col gap-5 px-4 py-6 ${brand?.primary_color ? "branded" : ""}`}
      style={brandStyle(brand?.primary_color ?? null)}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          {/* A school's own name only when it set one; otherwise the organization's. */}
          <BrandHeader
            brand={brand && { ...brand, display_name: brand.own.display_name ?? (brandSchool ? a.tenant.name : brand.display_name) }}
            fallbackName={a.tenant.name}
          />
          <p className="mt-1 text-sm text-text-muted">
            {tr("نقش شما:", "Your role:")} {a.roles.map((r) => roleLabels[r] ?? r).join(tr("، ", ", ")) || "—"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {can("tenant.billing.read") ? (
            <Link
              href={`/t/${tenantId}/billing`}
              className="inline-flex min-h-11 items-center rounded-[var(--radius-md)] border border-border px-4 text-sm font-semibold hover:bg-surface-muted"
            >
              {tr("اشتراک و صورت‌حساب", "Plan and billing")}
            </Link>
          ) : null}
          {a.via_support_grant ? null : <NotificationBell tenantId={tenantId} version={inboxVersion} />}
        </div>
      </div>
      <SectionIndex />
      {a.via_support_grant ? (
        <Alert>
          {tr(
            "شما با دسترسی موقت پشتیبانی وارد این فضا شده‌اید. همه بازدیدها ثبت می‌شود و فقط امکان مشاهده دارید.",
            "You are here through temporary support access. Every view is logged and you can only read.",
          )}
        </Alert>
      ) : null}
      {a.via_support_grant ? null : <InboxSection tenantId={tenantId} onChanged={() => setInboxVersion((v) => v + 1)} />}
      {can("guardian.children.read") ? <ChildrenSection tenantId={tenantId} /> : null}
      {a.roles.includes("parent_guardian") ? <MyLinkRequestsSection tenantId={tenantId} schools={schoolList} /> : null}
      {!a.via_support_grant && (can("guardian.children.read") || a.roles.includes("teacher") || can("notifications.manage")) ? (
        <ConversationsSection tenantId={tenantId} />
      ) : null}
      {a.roles.includes("student") ? <MyAttendanceSection tenantId={tenantId} /> : null}
      {a.via_support_grant ? null : <SafetyReportSection tenantId={tenantId} schools={schoolList} />}
      {can("safeguarding.manage") && !a.via_support_grant ? <SafeguardingQueueSection tenantId={tenantId} schools={schoolList} /> : null}
      {can("counseling.notes") && !a.via_support_grant ? <CounselingSection tenantId={tenantId} schools={schoolList} /> : null}
      {can("reports.read") ? <ReportsSection tenantId={tenantId} /> : null}
      <SchoolsSection
        tenantId={tenantId}
        schools={schools}
        reload={reloadSchools}
        canManage={can("tenant.schools.manage")}
      />
      {a.roles.some((r) => r === "teacher" || r === "student") ? (
        <MyClassesSection tenantId={tenantId} schools={schoolList} />
      ) : null}
      {a.roles.some((r) => r === "teacher" || r === "student") ? (
        <MyTimetableSection tenantId={tenantId} schools={schoolList} />
      ) : null}
      {a.roles.some((r) => r === "teacher" || r === "student") ? (
        <Card title={tr("یادگیری من", "My learning")}>
          <p className="text-sm">
            {tr(
              "محتوای کلاس‌ها، مسیرهای یادگیری و یادداشت‌های شما؛ با ذخیره برای آفلاین، بدون اینترنت هم در دسترس است.",
              "Your classes' content, learning paths and notes; keep items offline to use them without internet.",
            )}{" "}
            <a href={`/learn?tenant=${encodeURIComponent(tenantId)}`} className="text-accent underline">
              {tr("رفتن به یادگیری من", "Go to my learning")}
            </a>
          </p>
        </Card>
      ) : null}
      {can("tenant.regions.manage") || (regions.kind === "ok" && regions.data.length > 0 && can("tenant.members.manage")) ? (
        <RegionsSection
          tenantId={tenantId}
          regions={regions}
          reloadRegions={reloadRegions}
          schools={schoolList}
          reloadSchools={reloadSchools}
          canManage={can("tenant.regions.manage")}
        />
      ) : null}
      {can("academics.read") ? (
        <AcademicsSection
          tenantId={tenantId}
          schools={schoolList}
          perms={{
            manage: can("academics.manage"),
            enroll: can("academics.enrollments.manage"),
            assign: can("academics.assignments.manage"),
          }}
          membersVersion={membersVersion}
        />
      ) : null}
      {can("academics.read") ? (
        <PlanningSection tenantId={tenantId} schools={schoolList} canManage={can("academics.planning.manage")} />
      ) : null}
      {can("lms.content.manage") || can("lms.content.author") ? (
        <ContentSection tenantId={tenantId} schools={schoolList} canManage={can("lms.content.manage")} />
      ) : null}
      {can("assessment.manage") || can("assessment.author") ? (
        <AssignmentsSection tenantId={tenantId} schools={schoolList} canManage={can("assessment.manage")} />
      ) : null}
      {can("live.manage") || can("live.host") ? (
        <LiveSection tenantId={tenantId} schools={schoolList} canManage={can("live.manage")} />
      ) : null}
      {a.roles.some((r) => r === "teacher" || r === "student") ? <MyLiveSection tenantId={tenantId} /> : null}
      {can("assessment.manage") || can("assessment.author") ? (
        <ExamsSection tenantId={tenantId} schools={schoolList} canManage={can("assessment.manage")} />
      ) : null}
      {a.roles.includes("student") ? <MyAssignmentsSection tenantId={tenantId} /> : null}
      {a.roles.includes("student") ? <MyExamsSection tenantId={tenantId} /> : null}
      {a.roles.includes("student") ? <MyLearningSection tenantId={tenantId} /> : null}
      {a.roles.some((r) => r === "teacher" || r === "student") ? <AITutorSection tenantId={tenantId} /> : null}
      {can("learning.insights.read") || a.roles.includes("teacher") ? (
        <LearningInsightsSection tenantId={tenantId} schools={schoolList} wholeSchool={can("learning.insights.read")} />
      ) : null}
      {can("assessment.manage") || can("assessment.author") ? (
        <AIAssistantSection tenantId={tenantId} schools={schoolList} canManageContent={can("lms.content.manage")} />
      ) : null}
      {can("ai.manage") ? <AIAdminSection tenantId={tenantId} /> : null}
      {can("students.transfer") && !a.via_support_grant ? (
        <TransfersSection
          tenantId={tenantId}
          schools={schoolList}
          mySchools={brandTenantWide ? schoolList : schoolList.filter((s) => a.school_ids.includes(s.id))}
          onMoved={() => {
            // A move changes roles: the member list and every people picker refetch.
            setImportsVersion((v) => v + 1);
            setMembersVersion((v) => v + 1);
          }}
        />
      ) : null}
      {can("data.erase") && !a.via_support_grant ? (
        <PrivacySection tenantId={tenantId} onErased={() => setMembersVersion((v) => v + 1)} />
      ) : null}
      {can("branding.manage") && !a.via_support_grant ? (
        <BrandingSection
          tenantId={tenantId}
          schools={brandTenantWide ? schoolList : schoolList.filter((s) => a.school_ids.includes(s.id))}
          tenantWide={brandTenantWide}
          onChanged={() => void reloadBrand()}
        />
      ) : null}
      {can("tenant.members.read") ? (
        <MembersSection
          tenantId={tenantId}
          access={a}
          schools={schoolList}
          regions={regions.kind === "ok" ? regions.data : []}
          canManage={can("tenant.members.manage")}
          onChanged={() => setMembersVersion((v) => v + 1)}
          externalVersion={importsVersion}
        />
      ) : null}
      {can("tenant.members.manage") && schoolList.length > 0 ? (
        <ImportsSection
          tenantId={tenantId}
          schools={schoolList}
          onImported={() => {
            setImportsVersion((v) => v + 1);
            setMembersVersion((v) => v + 1);
          }}
        />
      ) : null}
      {can("attendance.record") || can("attendance.manage") ? (
        <AttendanceSection tenantId={tenantId} schools={schoolList} canManage={can("attendance.manage")} />
      ) : null}
      {can("notifications.send") || can("notifications.manage") ? (
        <BroadcastsSection tenantId={tenantId} schools={schoolList} canManage={can("notifications.manage")} />
      ) : null}
      {can("notifications.manage") ? <NotificationAdminSection tenantId={tenantId} tenantWide={brandTenantWide} /> : null}
      {can("tenant.guardians.manage") ? <GuardiansSection tenantId={tenantId} membersVersion={membersVersion} /> : null}
      {can("tenant.guardians.manage") && schoolList.length > 0 ? <LinkReviewSection tenantId={tenantId} schools={schoolList} /> : null}
      {can("tenant.consents.read") ? <ConsentHistorySection tenantId={tenantId} /> : null}
      {can("tenant.support.grant") ? <SupportSection tenantId={tenantId} /> : null}
      {a.via_support_grant ? null : <NotificationSettingsSection tenantId={tenantId} />}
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
      setNotice({ tone: "success", text: tr(`مدرسه «${s.name}» ساخته شد.`, `School "${s.name}" was created.`) });
      setForm(empty);
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={tr("مدارس", "Schools")}>
      <Loading state={schools} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("فهرست مدارس", "School list")} head={[tr("نام", "Name"), tr("شناسه", "Identifier"), tr("منطقه زمانی", "Time zone"), tr("تاریخ ایجاد", "Created")]}>
            {list.map((s) => (
              <tr key={s.id}>
                <td className={td}>{s.name}</td>
                <td className={td} dir="ltr">{s.code}</td>
                <td className={td} dir="ltr">{s.timezone}</td>
                <td className={td}>{formatJalaliDate(s.created_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label={tr("افزودن مدرسه", "Add school")} className="mt-5 grid gap-4 sm:grid-cols-3">
          {notice ? (
            <div className="sm:col-span-3">
              <Alert tone={notice.tone}>{notice.text}</Alert>
            </div>
          ) : null}
          <Field id="school-name" label={tr("نام مدرسه", "School name")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={errors.name} />
          <Field id="school-code" label={tr("شناسه مدرسه (لاتین)", "School identifier (Latin)")} dir="ltr" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} error={errors.code} />
          <Field id="school-tz" label={tr("منطقه زمانی", "Time zone")} dir="ltr" value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} error={errors.timezone} />
          <div className="sm:col-span-3">
            <Button type="submit" busy={busy}>
              {tr("افزودن مدرسه", "Add school")}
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
  regions,
  canManage,
  onChanged,
  externalVersion,
}: {
  tenantId: string;
  access: TenantAccess;
  schools: School[];
  regions: Region[];
  canManage: boolean;
  onChanged: () => void;
  /** Bumped when members were added elsewhere (Excel import), to refetch the page. */
  externalVersion: number;
}) {
  const [offset, setOffset] = useState(0);
  const [profileUser, setProfileUser] = useState<string | null>(null);
  const fetchMembers = useCallback(
    () => api.listMembers(tenantId, PAGE_SIZE, offset),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tenantId, offset, externalVersion],
  );
  const [members, reloadPage] = useLoad<MemberPage>(fetchMembers);
  const reload = async () => {
    await reloadPage();
    onChanged();
  };
  const regionName = (id: string) => {
    const r = regions.find((x) => x.id === id);
    return r ? `${regionKindLabels[r.kind]} ${r.name}` : "—";
  };
  const scopeName = (m: Member) =>
    m.region_id
      ? regionName(m.region_id)
      : m.school_id
        ? (schoolList.find((s) => s.id === m.school_id)?.name ?? "—")
        : tr("همه مدارس", "All schools");
  // Tenant-wide admins may assign any school; school admins only their own. The API derives
  // this from the effective permission scope, so an owner who also teaches somewhere keeps all.
  const assignable = assignableSchools(access, schoolList);
  const empty: MemberInput = {
    email: "",
    display_name: "",
    role: "teacher",
    school_id: null,
    region_id: null,
    initial_password: "",
  };
  const [form, setForm] = useState<MemberInput>(empty);
  const [errors, setErrors] = useState<Errors<MemberInput>>({});
  const [notice, setNotice] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const [rowBusy, setRowBusy] = useState<string | null>(null);

  const set = (key: keyof MemberInput) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value || (key === "school_id" || key === "region_id" ? null : "") }));

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const input = {
      ...form,
      school_id: form.school_id || null,
      region_id: form.region_id || null,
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
          ? tr(
              `«${res.member.display_name}» با نقش ${roleLabels[res.member.role] ?? res.member.role} اضافه شد.`,
              `"${res.member.display_name}" was added as ${roleLabels[res.member.role] ?? res.member.role}.`,
            )
          : tr(
              `نقش ${roleLabels[res.member.role] ?? res.member.role} به حساب موجود «${res.member.display_name}» داده شد.`,
              `The existing account "${res.member.display_name}" was given the role ${roleLabels[res.member.role] ?? res.member.role}.`,
            ),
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
      await api.setMemberStatus(tenantId, m.membership_id, m.status === "active" ? "suspended" : "active");
      await reload();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setRowBusy(null);
    }
  }

  return (
    <Card title={tr("اعضا", "Members")}>
      {notice && !canManage ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <Loading state={members} empty={(d) => d.items.length === 0}>
        {(page) => (
          <>
            <Table caption={tr("فهرست اعضا", "Member list")} head={[tr("نام", "Name"), tr("ایمیل", "Email"), tr("نقش", "Role"), tr("دامنه", "Scope"), tr("وضعیت", "Status"), tr("اقدام", "Action")]}>
              {page.items.map((m) => (
                <tr key={m.membership_id}>
                  <td className={td}>{m.display_name}</td>
                  <td className={td} dir="ltr">{m.email}</td>
                  <td className={td}>{roleLabels[m.role] ?? m.role}</td>
                  <td className={td}>{scopeName(m)}</td>
                  <td className={td}>
                    <Badge tone={m.status === "active" ? "success" : "danger"}>{m.status === "active" ? tr("فعال", "Active") : tr("تعلیق", "Suspended")}</Badge>
                  </td>
                  <td className={td}>
                    <div className="flex flex-wrap gap-2">
                      {canManage ? (
                        <Button
                          variant="ghost"
                          busy={rowBusy === m.membership_id}
                          onClick={() => void toggle(m)}
                          aria-label={`${m.status === "active" ? tr("تعلیق", "Suspend") : tr("فعال‌سازی", "Reactivate")} ${m.display_name} (${roleLabels[m.role] ?? m.role})`}
                        >
                          {m.status === "active" ? tr("تعلیق", "Suspend") : tr("فعال‌سازی", "Reactivate")}
                        </Button>
                      ) : null}
                      {(m.role === "student" || m.role === "teacher") && m.status === "active" ? (
                        <Button variant="ghost" onClick={() => setProfileUser(m.user_id)} aria-label={tr(`پروفایل ${m.display_name}`, `Profile of ${m.display_name}`)}>
                          {tr("پروفایل", "Profile")}
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </Table>
            <nav aria-label={tr("صفحه‌بندی اعضا", "Member pages")} className="mt-2 flex flex-wrap items-center gap-3 text-xs text-text-muted">
              <span>
                {tr(
                  `${toPersianDigits(page.offset + 1)} تا ${toPersianDigits(page.offset + page.items.length)} از ${toPersianDigits(page.total)} عضو`,
                  `${page.offset + 1} to ${page.offset + page.items.length} of ${page.total} members`,
                )}
              </span>
              {page.total > PAGE_SIZE ? (
                <>
                  <Button variant="ghost" disabled={page.offset === 0} onClick={() => setOffset(Math.max(0, page.offset - PAGE_SIZE))}>
                    {tr("صفحه قبل", "Previous page")}
                  </Button>
                  <Button
                    variant="ghost"
                    disabled={page.offset + page.items.length >= page.total}
                    onClick={() => setOffset(page.offset + PAGE_SIZE)}
                  >
                    {tr("صفحه بعد", "Next page")}
                  </Button>
                </>
              ) : null}
            </nav>
          </>
        )}
      </Loading>
      {profileUser ? <ProfilePanel key={profileUser} tenantId={tenantId} userId={profileUser} onClose={() => setProfileUser(null)} /> : null}
      {canManage ? (
        <form onSubmit={submit} noValidate aria-label={tr("افزودن عضو", "Add member")} className="mt-5 grid gap-4 sm:grid-cols-2">
          {notice ? (
            <div className="sm:col-span-2">
              <Alert tone={notice.tone}>{notice.text}</Alert>
            </div>
          ) : null}
          <Field id="member-name" label={tr("نام و نام خانوادگی", "Full name")} value={form.display_name} onChange={set("display_name")} error={errors.display_name} />
          <Field id="member-email" label={tr("ایمیل عضو", "Member email")} type="email" dir="ltr" value={form.email} onChange={set("email")} error={errors.email} />
          <Select id="member-role" label={tr("نقش", "Role")} value={form.role} onChange={set("role")} error={errors.role}>
            {tenantRoles.map((r) => (
              <option key={r} value={r}>
                {roleLabels[r] ?? r}
              </option>
            ))}
          </Select>
          <Select id="member-school" label={tr("مدرسه", "School")} value={form.school_id ?? ""} onChange={set("school_id")} error={errors.school_id}>
            <option value="">{schoolScopedRoles.has(form.role) ? tr("انتخاب کنید", "Choose") : tr("همه مدارس / بدون مدرسه", "All schools / no school")}</option>
            {assignable.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          {regionScopedRoles.has(form.role) ? (
            <Select id="member-region" label={tr("منطقه", "Region")} value={form.region_id ?? ""} onChange={set("region_id")} error={errors.region_id}>
              <option value="">{tr("انتخاب کنید", "Choose")}</option>
              {regions.map((r) => (
                <option key={r.id} value={r.id}>
                  {regionKindLabels[r.kind]} {r.name}
                </option>
              ))}
            </Select>
          ) : null}
          <Field
            id="member-password"
            label={tr("رمز اولیه", "Initial password")}
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={form.initial_password ?? ""}
            onChange={set("initial_password")}
            error={errors.initial_password}
            hint={tr("برای حساب جدید لازم است؛ اگر ایمیل قبلاً ثبت شده باشد، رمز آن تغییر نمی‌کند.", "Needed for a new account; if the email is already registered, its password does not change.")}
          />
          <div className="sm:col-span-2">
            <Button type="submit" busy={busy}>
              {tr("افزودن عضو", "Add member")}
            </Button>
          </div>
        </form>
      ) : null}
    </Card>
  );
}

// --- Support access -------------------------------------------------------------------------

function SupportSection({ tenantId }: { tenantId: string }) {
  const fetchGrants = useCallback(() => api.listSupportGrants(tenantId), [tenantId]);
  const [grants, reload] = useLoad<SupportGrant[]>(fetchGrants);
  const empty: SupportGrantInput = { support_user_email: "", reason: "", duration_hours: 4 };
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
      setNotice({ tone: "success", text: tr(`دسترسی موقت تا ${formatJalaliDateTime(g.expires_at)} داده شد.`, `Temporary access granted until ${formatJalaliDateTime(g.expires_at)}.`) });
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
    <Card title={tr("دسترسی موقت پشتیبانی", "Temporary support access")}>
      <p className="mb-4 text-sm text-text-muted">
        {tr(
          "کارشناس پشتیبانی پلتفرم بدون اجازه شما به داده‌های این فضا دسترسی ندارد. با این فرم دسترسی فقط‌خواندنی و زمان‌دار می‌دهید؛ هر استفاده در گزارش ممیزی ثبت می‌شود.",
          "Platform support staff cannot see this space's data without your permission. This form grants read-only, time-limited access; every use is recorded in the audit log.",
        )}
      </p>
      <Loading state={grants} empty={(d) => d.length === 0}>
        {(list) => (
          <Table caption={tr("دسترسی‌های پشتیبانی", "Support access grants")} head={[tr("کارشناس", "Agent"), tr("دلیل", "Reason"), tr("پایان", "Ends"), tr("وضعیت", "Status"), tr("اقدام", "Action")]}>
            {list.map((g) => (
              <tr key={g.id}>
                <td className={td} dir="ltr">{g.support_user_email}</td>
                <td className={td}>{g.reason}</td>
                <td className={td}>{formatJalaliDateTime(g.expires_at)}</td>
                <td className={td}>
                  <Badge tone={g.active ? "success" : "neutral"}>{g.active ? tr("فعال", "Active") : g.revoked_at ? tr("لغوشده", "Revoked") : tr("منقضی", "Expired")}</Badge>
                </td>
                <td className={td}>
                  {g.active ? (
                    <Button variant="ghost" busy={rowBusy === g.id} onClick={() => void revoke(g)} aria-label={tr(`لغو دسترسی ${g.support_user_email}`, `Revoke access of ${g.support_user_email}`)}>
                      {tr("لغو", "Revoke")}
                    </Button>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
      <form onSubmit={submit} noValidate aria-label={tr("دادن دسترسی پشتیبانی", "Grant support access")} className="mt-5 grid gap-4 sm:grid-cols-2">
        {notice ? (
          <div className="sm:col-span-2">
            <Alert tone={notice.tone}>{notice.text}</Alert>
          </div>
        ) : null}
        <Field id="grant-email" label={tr("ایمیل کارشناس پشتیبانی", "Support agent email")} type="email" dir="ltr" value={form.support_user_email} onChange={(e) => setForm({ ...form, support_user_email: e.target.value })} error={errors.support_user_email} />
        <Field
          id="grant-hours"
          label={tr("مدت (ساعت)", "Duration (hours)")}
          type="number"
          inputMode="numeric"
          min={1}
          max={72}
          dir="ltr"
          value={String(form.duration_hours)}
          onChange={(e) => setForm({ ...form, duration_hours: Number(e.target.value) })}
          error={errors.duration_hours}
        />
        <div className="sm:col-span-2">
          <Field id="grant-reason" label={tr("دلیل", "Reason")} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} error={errors.reason} hint={tr("مثال: بررسی مشکل ورود معلمان، تیکت ۱۲۳", "Example: teachers cannot sign in, ticket 123")} />
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" busy={busy}>
            {tr("دادن دسترسی", "Grant access")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
