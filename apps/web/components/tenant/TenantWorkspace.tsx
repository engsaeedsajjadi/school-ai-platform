"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import {
  ArrowLeftRight,
  Baby,
  BarChart3,
  BellDot,
  BellRing,
  BookOpen,
  Bot,
  CalendarCheck,
  CalendarDays,
  CalendarRange,
  ClipboardCheck,
  ClipboardList,
  CreditCard,
  Eraser,
  FileQuestion,
  FileSpreadsheet,
  FileText,
  Flag,
  GraduationCap,
  HeartHandshake,
  History,
  Inbox,
  LayoutDashboard,
  Library,
  LifeBuoy,
  Link2,
  MapPinned,
  Megaphone,
  MessagesSquare,
  MonitorPlay,
  Palette,
  PenLine,
  Route,
  School as SchoolIcon,
  Settings2,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  UserCheck,
  UserPlus,
  Users,
  UsersRound,
  Video,
} from "lucide-react";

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

import { usePageChrome, type NavGroup } from "../shell/context";
import { Alert, Badge, Button, buttonClass, Card, Field, Select } from "../ui";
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
import { RoleOverview } from "./RoleOverview";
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
        const found = document.getElementById(id) ?? (HASH_FALLBACK[id] ? document.getElementById(HASH_FALLBACK[id]) : null);
        // A navigation anchor wraps a section: focus the named section itself, so it is announced.
        const el = found?.hasAttribute("data-ws-section") ? (found.querySelector<HTMLElement>("section[aria-label]") ?? found) : found;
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

  // One registry of the sections this person can see. Each condition is the one the page used
  // before the redesign, unchanged; the registry only adds a group, an icon and an anchor, so the
  // sidebar, the command palette and the page are built from the same list.
  const noSupport = !a.via_support_grant;
  const teachOrLearn = a.roles.some((r) => r === "teacher" || r === "student");
  const isStudent = a.roles.includes("student");
  const mySchools = brandTenantWide ? schoolList : schoolList.filter((s) => a.school_ids.includes(s.id));
  const sections: WorkspaceSection[] = [
    { key: "inbox", group: "overview", show: noSupport, icon: <Inbox />, label: tr("اعلان‌های من", "My notifications"),
      node: <InboxSection tenantId={tenantId} onChanged={() => setInboxVersion((v) => v + 1)} /> },
    { key: "children", group: "overview", show: can("guardian.children.read"), icon: <Baby />, label: tr("فرزندان من", "My children"),
      node: <ChildrenSection tenantId={tenantId} /> },
    { key: "link-requests", group: "overview", show: a.roles.includes("parent_guardian"), icon: <Link2 />, label: tr("درخواست اتصال به فرزند", "Ask to link a child"),
      node: <MyLinkRequestsSection tenantId={tenantId} schools={schoolList} /> },
    { key: "conversations", group: "overview", show: noSupport && (can("guardian.children.read") || a.roles.includes("teacher") || can("notifications.manage")),
      icon: <MessagesSquare />, label: tr("گفتگو با مدرسه و اولیا", "Conversations"), node: <ConversationsSection tenantId={tenantId} /> },
    { key: "my-attendance", group: "overview", show: isStudent, icon: <CalendarCheck />, label: tr("حضور و غیاب من", "My attendance"),
      node: <MyAttendanceSection tenantId={tenantId} /> },
    { key: "my-classes", group: "teaching", show: teachOrLearn, icon: <BookOpen />, label: tr("کلاس‌های من", "My classes"),
      node: <MyClassesSection tenantId={tenantId} schools={schoolList} /> },
    { key: "my-timetable", group: "teaching", show: teachOrLearn, icon: <CalendarDays />, label: tr("برنامه هفتگی من", "My timetable"),
      node: <MyTimetableSection tenantId={tenantId} schools={schoolList} /> },
    { key: "my-learning-link", group: "teaching", show: teachOrLearn, icon: <Library />, label: tr("یادگیری من (آفلاین)", "My learning (offline)"),
      node: (
        <Card title={tr("یادگیری من", "My learning")} icon={<Library />}>
          <p className="text-body-sm">
            {tr(
              "محتوای کلاس‌ها، مسیرهای یادگیری و یادداشت‌های شما؛ با ذخیره برای آفلاین، بدون اینترنت هم در دسترس است.",
              "Your classes' content, learning paths and notes; keep items offline to use them without internet.",
            )}{" "}
            <a href={`/learn?tenant=${encodeURIComponent(tenantId)}`} className="font-semibold text-primary underline underline-offset-4">
              {tr("رفتن به یادگیری من", "Go to my learning")}
            </a>
          </p>
        </Card>
      ) },
    { key: "my-live", group: "teaching", show: teachOrLearn, icon: <MonitorPlay />, label: tr("کلاس‌های زنده من", "My live classes"),
      node: <MyLiveSection tenantId={tenantId} /> },
    { key: "live", group: "teaching", show: can("live.manage") || can("live.host"), icon: <Video />, label: tr("کلاس‌های زنده", "Live classes"),
      node: <LiveSection tenantId={tenantId} schools={schoolList} canManage={can("live.manage")} /> },
    { key: "attendance", group: "teaching", show: can("attendance.record") || can("attendance.manage"), icon: <UserCheck />, label: tr("حضور و غیاب", "Attendance"),
      node: <AttendanceSection tenantId={tenantId} schools={schoolList} canManage={can("attendance.manage")} /> },
    { key: "academics", group: "teaching", show: can("academics.read"), icon: <GraduationCap />, label: tr("ساختار آموزشی", "Academic structure"),
      node: (
        <AcademicsSection
          tenantId={tenantId}
          schools={schoolList}
          perms={{ manage: can("academics.manage"), enroll: can("academics.enrollments.manage"), assign: can("academics.assignments.manage") }}
          membersVersion={membersVersion}
        />
      ) },
    { key: "planning", group: "teaching", show: can("academics.read"), icon: <CalendarRange />, label: tr("برنامه‌ریزی آموزشی", "Academic planning"),
      node: <PlanningSection tenantId={tenantId} schools={schoolList} canManage={can("academics.planning.manage")} /> },
    { key: "content", group: "teaching", show: can("lms.content.manage") || can("lms.content.author"), icon: <FileText />, label: tr("محتوای آموزشی", "Learning content"),
      node: <ContentSection tenantId={tenantId} schools={schoolList} canManage={can("lms.content.manage")} /> },
    { key: "my-assignments", group: "assessment", show: isStudent, icon: <ClipboardCheck />, label: tr("تکالیف من", "My assignments"),
      node: <MyAssignmentsSection tenantId={tenantId} /> },
    { key: "my-exams", group: "assessment", show: isStudent, icon: <PenLine />, label: tr("آزمون‌های من", "My exams"),
      node: <MyExamsSection tenantId={tenantId} /> },
    { key: "my-learning", group: "assessment", show: isStudent, icon: <Route />, label: tr("مسیر یادگیری من", "My learning path"),
      node: <MyLearningSection tenantId={tenantId} /> },
    { key: "assignments", group: "assessment", show: can("assessment.manage") || can("assessment.author"), icon: <ClipboardList />, label: tr("تکالیف و نمره‌ها", "Assignments and grades"),
      node: <AssignmentsSection tenantId={tenantId} schools={schoolList} canManage={can("assessment.manage")} /> },
    { key: "exams", group: "assessment", show: can("assessment.manage") || can("assessment.author"), icon: <FileQuestion />, label: tr("بانک سؤال و آزمون", "Question bank and exams"),
      node: <ExamsSection tenantId={tenantId} schools={schoolList} canManage={can("assessment.manage")} /> },
    { key: "learning", group: "assessment", show: can("learning.insights.read") || a.roles.includes("teacher"), icon: <TrendingUp />, label: tr("یادگیری تطبیقی کلاس‌ها", "Adaptive learning"),
      node: <LearningInsightsSection tenantId={tenantId} schools={schoolList} wholeSchool={can("learning.insights.read")} /> },
    { key: "ai-tutor", group: "ai", show: teachOrLearn, icon: <Bot />, label: tr("معلم هوشمند", "AI tutor"),
      node: <AITutorSection tenantId={tenantId} /> },
    { key: "ai-assistant", group: "ai", show: can("assessment.manage") || can("assessment.author"), icon: <Sparkles />, label: tr("دستیار هوشمند معلم", "Teacher's AI assistant"),
      node: <AIAssistantSection tenantId={tenantId} schools={schoolList} canManageContent={can("lms.content.manage")} /> },
    { key: "ai-admin", group: "ai", show: can("ai.manage"), icon: <Settings2 />, label: tr("تنظیمات هوش مصنوعی", "AI settings"),
      node: <AIAdminSection tenantId={tenantId} /> },
    { key: "safety-report", group: "care", show: noSupport, icon: <Flag />, label: tr("گزارش رفتار یا محتوای نامناسب", "Report a concern"),
      node: <SafetyReportSection tenantId={tenantId} schools={schoolList} /> },
    { key: "safeguarding", group: "care", show: can("safeguarding.manage") && noSupport, icon: <ShieldAlert />, label: tr("گزارش‌های حفاظت از دانش‌آموزان", "Safeguarding reports"),
      node: <SafeguardingQueueSection tenantId={tenantId} schools={schoolList} /> },
    { key: "counseling", group: "care", show: can("counseling.notes") && noSupport, icon: <HeartHandshake />, label: tr("یادداشت‌های مشاوره", "Counseling notes"),
      node: <CounselingSection tenantId={tenantId} schools={schoolList} /> },
    { key: "broadcasts", group: "comms", show: can("notifications.send") || can("notifications.manage"), icon: <Megaphone />, label: tr("پیام به کلاس‌ها و مدرسه", "Messages to classes"),
      node: <BroadcastsSection tenantId={tenantId} schools={schoolList} canManage={can("notifications.manage")} /> },
    { key: "notification-admin", group: "comms", show: can("notifications.manage"), icon: <BellRing />, label: tr("مدیریت اعلان‌ها", "Notification management"),
      node: <NotificationAdminSection tenantId={tenantId} tenantWide={brandTenantWide} /> },
    { key: "notification-settings", group: "comms", show: noSupport, icon: <BellDot />, label: tr("تنظیمات اعلان", "Notification settings"),
      node: <NotificationSettingsSection tenantId={tenantId} /> },
    { key: "schools", group: "org", show: true, icon: <SchoolIcon />, label: tr("مدارس", "Schools"),
      node: <SchoolsSection tenantId={tenantId} schools={schools} reload={reloadSchools} canManage={can("tenant.schools.manage")} /> },
    { key: "regions", group: "org", show: can("tenant.regions.manage") || (regions.kind === "ok" && regions.data.length > 0 && can("tenant.members.manage")),
      icon: <MapPinned />, label: tr("مناطق", "Regions"),
      node: (
        <RegionsSection
          tenantId={tenantId}
          regions={regions}
          reloadRegions={reloadRegions}
          schools={schoolList}
          reloadSchools={reloadSchools}
          canManage={can("tenant.regions.manage")}
        />
      ) },
    { key: "members", group: "org", show: can("tenant.members.read"), icon: <UsersRound />, label: tr("اعضا", "Members"),
      node: (
        <MembersSection
          tenantId={tenantId}
          access={a}
          schools={schoolList}
          regions={regions.kind === "ok" ? regions.data : []}
          canManage={can("tenant.members.manage")}
          onChanged={() => setMembersVersion((v) => v + 1)}
          externalVersion={importsVersion}
        />
      ) },
    { key: "imports", group: "org", show: can("tenant.members.manage") && schoolList.length > 0, icon: <FileSpreadsheet />, label: tr("ورود گروهی از اکسل", "Bulk import"),
      node: (
        <ImportsSection
          tenantId={tenantId}
          schools={schoolList}
          onImported={() => {
            setImportsVersion((v) => v + 1);
            setMembersVersion((v) => v + 1);
          }}
        />
      ) },
    { key: "guardians", group: "org", show: can("tenant.guardians.manage"), icon: <Users />, label: tr("اولیا و دانش‌آموزان", "Guardians and students"),
      node: <GuardiansSection tenantId={tenantId} membersVersion={membersVersion} /> },
    { key: "link-review", group: "org", show: can("tenant.guardians.manage") && schoolList.length > 0, icon: <UserPlus />, label: tr("درخواست‌های اتصال اولیا", "Guardian link requests"),
      node: <LinkReviewSection tenantId={tenantId} schools={schoolList} /> },
    { key: "transfers", group: "org", show: can("students.transfer") && noSupport, icon: <ArrowLeftRight />, label: tr("جابه‌جایی‌های تحصیلی", "School transfers"),
      node: (
        <TransfersSection
          tenantId={tenantId}
          schools={schoolList}
          mySchools={mySchools}
          onMoved={() => {
            // A move changes roles: the member list and every people picker refetch.
            setImportsVersion((v) => v + 1);
            setMembersVersion((v) => v + 1);
          }}
        />
      ) },
    { key: "reports", group: "governance", show: can("reports.read"), icon: <BarChart3 />, label: tr("گزارش‌های مدیریتی", "Management reports"),
      node: <ReportsSection tenantId={tenantId} /> },
    { key: "consents", group: "governance", show: can("tenant.consents.read"), icon: <History />, label: tr("سابقه رضایت‌های اولیا", "Consent history"),
      node: <ConsentHistorySection tenantId={tenantId} /> },
    { key: "privacy", group: "governance", show: can("data.erase") && noSupport, icon: <Eraser />, label: tr("پاک‌سازی اطلاعات فردی", "Personal data erasure"),
      node: <PrivacySection tenantId={tenantId} onErased={() => setMembersVersion((v) => v + 1)} /> },
    { key: "branding", group: "governance", show: can("branding.manage") && noSupport, icon: <Palette />, label: tr("برند و ظاهر", "Branding"),
      node: <BrandingSection tenantId={tenantId} schools={mySchools} tenantWide={brandTenantWide} onChanged={() => void reloadBrand()} /> },
    { key: "support", group: "governance", show: can("tenant.support.grant"), icon: <LifeBuoy />, label: tr("دسترسی موقت پشتیبانی", "Temporary support access"),
      node: <SupportSection tenantId={tenantId} /> },
  ];
  // The day's figures for this person's roles go first; they link only to sections shown below.
  const shownKeys = new Set(sections.filter((x) => x.show).map((x) => x.key));
  const readOnly = a.roles.length > 0 && a.roles.every((r) => r === "auditor");
  sections.unshift({
    key: "today",
    group: "overview",
    show: can("reports.read") || can("guardian.children.read") || teachOrLearn || readOnly,
    icon: <LayoutDashboard />,
    label: tr("خلاصه امروز", "Today at a glance"),
    node: <RoleOverview tenantId={tenantId} roles={a.roles} can={can} visible={shownKeys} />,
  });
  const visible = sections.filter((x) => x.show);
  const grouped = SECTION_GROUPS.map((g) => ({ ...g, items: visible.filter((x) => x.group === g.key) })).filter((g) => g.items.length);

  return (
    <WorkspaceChrome
      tenantName={a.tenant.name}
      groups={grouped}
      tenantId={tenantId}
      bell={a.via_support_grant ? null : inboxVersion}
    >
      <main
        className={`mx-auto flex w-full max-w-6xl flex-col gap-6 px-3 py-5 sm:px-5 lg:px-8 lg:py-7 ${brand?.primary_color ? "branded" : ""}`}
        style={brandStyle(brand?.primary_color ?? null)}
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            {/* A school's own name only when it set one; otherwise the organization's. */}
            <BrandHeader
              brand={brand && { ...brand, display_name: brand.own.display_name ?? (brandSchool ? a.tenant.name : brand.display_name) }}
              fallbackName={a.tenant.name}
            />
            <p className="mt-2 flex flex-wrap items-center gap-2 text-body-sm text-text-muted">
              {tr("نقش شما:", "Your role:")}
              {a.roles.length ? a.roles.map((r) => (
                <Badge key={r} tone="primary">
                  {roleLabels[r] ?? r}
                </Badge>
              )) : "—"}
            </p>
          </div>
          {can("tenant.billing.read") ? (
            <Link href={`/t/${tenantId}/billing`} className={buttonClass("secondary")}>
              <CreditCard aria-hidden="true" />
              {tr("اشتراک و صورت‌حساب", "Plan and billing")}
            </Link>
          ) : null}
        </div>
        <SectionIndex />
        {a.via_support_grant ? (
          <Alert tone="warning">
            {tr(
              "شما با دسترسی موقت پشتیبانی وارد این فضا شده‌اید. همه بازدیدها ثبت می‌شود و فقط امکان مشاهده دارید.",
              "You are here through temporary support access. Every view is logged and you can only read.",
            )}
          </Alert>
        ) : null}
        {grouped.map((g) => (
          <div key={g.key} data-ws-group={g.key} className="flex flex-col gap-5">
            <h2 className="flex items-center gap-3 pt-2 text-caption font-bold tracking-wide text-text-muted">
              <span>{g.label}</span>
              <span aria-hidden="true" className="h-px flex-1 bg-border" />
            </h2>
            {g.items.map((x) => (
              <div key={x.key} id={`ws-${x.key}`} data-ws-section={x.key} className="min-w-0">
                {x.node}
              </div>
            ))}
          </div>
        ))}
      </main>
    </WorkspaceChrome>
  );
}

type GroupKey = "overview" | "teaching" | "assessment" | "ai" | "care" | "comms" | "org" | "governance";

type WorkspaceSection = { key: string; group: GroupKey; show: boolean; icon: React.ReactNode; label: string; node: React.ReactNode };

const SECTION_GROUPS: { key: GroupKey; label: string }[] = [
  { key: "overview", label: tr("نمای کلی", "Overview") },
  { key: "teaching", label: tr("آموزش و کلاس", "Teaching and classes") },
  { key: "assessment", label: tr("سنجش و یادگیری", "Assessment and learning") },
  { key: "ai", label: tr("هوش مصنوعی", "AI") },
  { key: "care", label: tr("ایمنی و مشاوره", "Safety and counseling") },
  { key: "comms", label: tr("ارتباطات", "Communication") },
  { key: "org", label: tr("سازمان و افراد", "Organization and people") },
  { key: "governance", label: tr("گزارش و تنظیمات", "Reports and settings") },
];

/** Gives the frame this workspace's sections (sidebar and command palette) and its bell. */
function WorkspaceChrome({
  tenantName,
  tenantId,
  groups,
  bell,
  children,
}: {
  tenantName: string;
  tenantId: string;
  groups: { key: string; label: string; items: WorkspaceSection[] }[];
  /** The inbox version the bell refetches on, or null where this person has no bell. */
  bell: number | null;
  children: React.ReactNode;
}) {
  const signature = groups.map((g) => `${g.key}:${g.items.map((i) => i.key).join(",")}`).join("|");
  const navGroups = useMemo<NavGroup[]>(
    () => groups.map((g) => ({ key: g.key, label: g.label, items: g.items.map((x) => ({ key: x.key, label: x.label, href: `#ws-${x.key}`, icon: x.icon })) })),
    // The labels and icons follow the keys; rebuild only when the set of sections changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [signature],
  );
  // Built from plain values only: a new element on every render would update the frame every render.
  const chrome = useMemo(
    () => ({
      context: tenantName,
      groups: navGroups,
      breadcrumb: [{ label: tr("پیشخوان", "Dashboard"), href: "/" }, { label: tenantName }],
      headerSlot: bell === null ? null : <NotificationBell tenantId={tenantId} version={bell} />,
    }),
    [tenantName, tenantId, navGroups, bell],
  );
  usePageChrome(chrome);
  return <>{children}</>;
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
