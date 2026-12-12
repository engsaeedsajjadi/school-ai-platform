// Client for phase 8 (ADR-0020): the notification inbox and settings, Web Push, school
// messages, class attendance, and the guardian portal (children, link requests and
// conversations with the school). The API decides who may see what; the page only shows it.

import type { MyAssignmentRow, MyExamRow, MyTimetableEntry } from "./api";
import { request } from "./api";

export const CATEGORIES = [
  "assignment_new",
  "assignment_due_soon",
  "grade_recorded",
  "attendance_absent",
  "attendance_late",
  "exam_new",
  "exam_results",
  "live_new",
  "live_changed",
  "message",
  "conversation",
  "academic_alert",
  "weekly_report",
  "guardian_link",
  "review_due",
] as const;
export type Category = (typeof CATEGORIES)[number];
export type Channel = "email" | "sms" | "push";
export type PrefChannel = Channel | "in_app";
export type DeliveryStatus = "queued" | "sending" | "sent" | "failed" | "skipped";

export type DeliveryState = { channel: Channel; status: DeliveryStatus; sent_at: string | null };
export type Notification = {
  id: string;
  category: Category;
  title: string;
  body: string;
  link: string | null;
  created_at: string;
  read_at: string | null;
  deliveries: DeliveryState[];
};

export type PreferenceRow = {
  category: Category;
  channel: PrefChannel;
  enabled: boolean;
  default: boolean;
  /** False when the server has no provider for the channel; the switch is shown off. */
  available: boolean;
};

export type PushConfig = { enabled: boolean; vapid_public_key: string | null };
export type PushSubscription = { id: string; label: string; created_at: string; last_success_at: string | null };

export type Template = {
  category: Category;
  locale: "fa" | "en";
  title: string;
  body: string;
  custom: boolean;
  placeholders: string[];
  updated_at: string | null;
};

export type FailedDelivery = {
  id: string;
  notification_id: string;
  user_id: string;
  display_name: string;
  category: Category;
  title: string;
  channel: Channel;
  attempts: number;
  error_code: string | null;
  created_at: string;
  updated_at: string | null;
};

export type Audience = "school" | "grade_level" | "classroom" | "teacher_assignment";
export type BroadcastInput = {
  audience: Audience;
  target_id: string | null;
  title: string;
  body: string;
  to_students: boolean;
  to_guardians: boolean;
  to_teachers: boolean;
  urgent: boolean;
  scheduled_at: string | null;
};
export type Broadcast = BroadcastInput & {
  id: string;
  school_id: string;
  sender_user_id: string;
  status: "scheduled" | "sent" | "cancelled";
  scheduled_at: string;
  sent_at: string | null;
  recipient_count: number;
  created_at: string;
};

// --- Attendance -----------------------------------------------------------------------------

export type MarkStatus = "present" | "absent" | "late" | "excused";
export type SheetRow = {
  student_user_id: string;
  display_name: string;
  status: MarkStatus | null;
  late_minutes: number | null;
  note: string | null;
  recorded_at: string | null;
  row_version: number | null;
};
export type Sheet = {
  teacher_assignment_id: string;
  classroom_id: string;
  classroom_name: string;
  subject_name: string;
  on_date: string;
  rows: SheetRow[];
};
export type MarkInput = { student_user_id: string; status: MarkStatus; late_minutes?: number | null; note?: string | null };
export type SummaryRow = {
  student_user_id: string;
  display_name: string;
  present: number;
  absent: number;
  late: number;
  excused: number;
};
export type AttendanceRecord = { on_date: string; subject_name: string; status: MarkStatus; late_minutes: number | null };

// --- Guardian portal ------------------------------------------------------------------------

export type Relationship = "mother" | "father" | "legal_guardian" | "other";
export type ChildOverview = {
  student_user_id: string;
  display_name: string;
  relationship: Relationship;
  school_ids: string[];
  classroom_names: string[];
  average_percent: string | null;
  assignments_open: number;
  assignments_missing: number;
  exams_upcoming: number;
  absences_30d: number;
  lates_30d: number;
  next_live_at: string | null;
  alerts: number;
};
export type GradeRow = {
  source: "assignment" | "exam";
  subject_name: string;
  title: string;
  score: string;
  max_score: string;
  graded_at: string;
};
export type ReportCard = {
  official: false;
  overall_percent: string | null;
  rows: { subject_name: string; average_percent: string; items: number }[];
};
export type WeekSummary = { due: number; exams: number; grades: number; absences: number; lates: number };
export type ChildLive = {
  id: string;
  title: string;
  subject_name: string;
  status: "scheduled" | "live" | "ended" | "cancelled";
  scheduled_start_at: string;
  scheduled_end_at: string;
  attended_seconds: number | null;
};
export type ChildAlert = { id: string; title: string; body: string; created_at: string };
export type TeacherOption = { teacher_user_id: string; display_name: string; subject_name: string };
export type Progress = { completed: number; in_progress: number };

export type LinkStatus = "pending" | "approved" | "rejected" | "withdrawn";
export type LinkRequestInput = {
  school_id: string;
  student_number: string;
  student_birth_date: string;
  relationship: Relationship;
  note?: string | null;
};
export type LinkRequest = {
  id: string;
  school_id: string;
  school_name: string;
  student_number: string;
  relationship: Relationship;
  status: LinkStatus;
  created_at: string;
  decided_at: string | null;
  decision_reason: string | null;
};
export type LinkReview = {
  id: string;
  guardian_user_id: string;
  guardian_name: string;
  guardian_email: string;
  student_number: string;
  student_birth_date: string;
  relationship: Relationship;
  note: string | null;
  status: LinkStatus;
  matched_student_user_id: string | null;
  matched_student_name: string | null;
  already_linked: boolean;
  created_at: string;
  decided_at: string | null;
  decision_reason: string | null;
};
export type VerificationMethod = "in_person_documents" | "school_records" | "official_letter";

export type Conversation = {
  id: string;
  school_id: string;
  student_user_id: string;
  student_name: string;
  guardian_user_id: string;
  guardian_name: string;
  teacher_user_id: string | null;
  teacher_name: string | null;
  subject: string;
  status: "open" | "closed";
  last_message_at: string;
  unread: boolean;
  my_side: "guardian" | "staff";
};
export type ConversationMessage = { id: string; sender_user_id: string; sender_name: string; body: string; created_at: string; mine: boolean };

// --- Requests -------------------------------------------------------------------------------

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const S = (tid: string, sid: string) => `${T(tid)}/schools/${enc(sid)}`;
const C = (tid: string, child: string) => `${T(tid)}/my-children/${enc(child)}`;

function send<T>(path: string, method: string, body?: unknown): Promise<T> {
  return request<T>(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const text = q.toString();
  return text ? `?${text}` : "";
}

export const notify = {
  inbox: (tid: string, opts: { unread?: boolean; before?: string; limit?: number } = {}) =>
    request<Notification[]>(`${T(tid)}/notifications${qs(opts)}`),
  unreadCount: (tid: string) => request<{ count: number }>(`${T(tid)}/notifications/unread-count`),
  /** Marks the given notifications read, or all of them when ids is null. */
  markRead: (tid: string, ids: string[] | null) => send<{ updated: number }>(`${T(tid)}/notifications/read`, "POST", { ids }),
  preferences: (tid: string) => request<PreferenceRow[]>(`${T(tid)}/notification-preferences`),
  savePreferences: (tid: string, items: { category: Category; channel: PrefChannel; enabled: boolean }[]) =>
    send<PreferenceRow[]>(`${T(tid)}/notification-preferences`, "PUT", { items }),
  pushConfig: (tid: string) => request<PushConfig>(`${T(tid)}/push/config`),
  pushSubscriptions: (tid: string) => request<PushSubscription[]>(`${T(tid)}/push/subscriptions`),
  subscribePush: (tid: string, body: { endpoint: string; keys: { p256dh: string; auth: string }; label: string }) =>
    send<PushSubscription>(`${T(tid)}/push/subscriptions`, "POST", body),
  unsubscribePush: (tid: string, id: string) => send<void>(`${T(tid)}/push/subscriptions/${enc(id)}`, "DELETE"),
  // Academic admins
  templates: (tid: string) => request<Template[]>(`${T(tid)}/notification-templates`),
  saveTemplate: (tid: string, category: Category, locale: string, body: { title: string; body: string }) =>
    send<Template>(`${T(tid)}/notification-templates/${enc(category)}/${enc(locale)}`, "PUT", body),
  resetTemplate: (tid: string, category: Category, locale: string) =>
    send<void>(`${T(tid)}/notification-templates/${enc(category)}/${enc(locale)}`, "DELETE"),
  failed: (tid: string) => request<FailedDelivery[]>(`${T(tid)}/notification-deliveries/failed`),
  retry: (tid: string, id: string) => send<{ id: string; status: DeliveryStatus }>(`${T(tid)}/notification-deliveries/${enc(id)}/retry`, "POST"),
  broadcasts: (tid: string, sid: string) => request<Broadcast[]>(`${S(tid, sid)}/broadcasts`),
  createBroadcast: (tid: string, sid: string, body: BroadcastInput) => send<Broadcast>(`${S(tid, sid)}/broadcasts`, "POST", body),
  cancelBroadcast: (tid: string, sid: string, id: string) => send<Broadcast>(`${S(tid, sid)}/broadcasts/${enc(id)}/cancel`, "POST"),
};

export const attendance = {
  sheet: (tid: string, sid: string, teacherAssignmentId: string, onDate: string) =>
    request<Sheet>(`${S(tid, sid)}/attendance${qs({ teacher_assignment_id: teacherAssignmentId, on_date: onDate })}`),
  save: (tid: string, sid: string, body: { teacher_assignment_id: string; on_date: string; marks: MarkInput[] }) =>
    send<Sheet>(`${S(tid, sid)}/attendance`, "PUT", body),
  summary: (tid: string, sid: string, classroomId: string, start: string, end: string) =>
    request<SummaryRow[]>(`${S(tid, sid)}/attendance/summary${qs({ classroom_id: classroomId, start, end })}`),
  mine: (tid: string, days = 30) => request<AttendanceRecord[]>(`${T(tid)}/my-attendance${qs({ days })}`),
};

export const portal = {
  overview: (tid: string, child: string) => request<ChildOverview>(`${C(tid, child)}/overview`),
  grades: (tid: string, child: string) => request<GradeRow[]>(`${C(tid, child)}/grades`),
  reportCard: (tid: string, child: string) => request<ReportCard>(`${C(tid, child)}/report-card`),
  assignments: (tid: string, child: string) => request<MyAssignmentRow[]>(`${C(tid, child)}/assignments`),
  exams: (tid: string, child: string) => request<MyExamRow[]>(`${C(tid, child)}/exams`),
  attendance: (tid: string, child: string, days = 60) => request<AttendanceRecord[]>(`${C(tid, child)}/attendance${qs({ days })}`),
  timetable: (tid: string, child: string, on?: string) => request<MyTimetableEntry[]>(`${C(tid, child)}/timetable${qs({ on })}`),
  week: (tid: string, child: string) => request<WeekSummary>(`${C(tid, child)}/week`),
  live: (tid: string, child: string) => request<ChildLive[]>(`${C(tid, child)}/live-sessions`),
  progress: (tid: string, child: string) => request<Progress>(`${C(tid, child)}/progress`),
  alerts: (tid: string, child: string) => request<ChildAlert[]>(`${C(tid, child)}/alerts`),
  teachers: (tid: string, child: string) => request<TeacherOption[]>(`${C(tid, child)}/teachers`),
  startConversation: (tid: string, child: string, body: { subject: string; body: string; teacher_user_id: string | null }) =>
    send<Conversation>(`${C(tid, child)}/conversations`, "POST", body),
  // Link requests: the guardian's own, and the school's review queue
  myLinkRequests: (tid: string) => request<LinkRequest[]>(`${T(tid)}/my-link-requests`),
  requestLink: (tid: string, body: LinkRequestInput) => send<LinkRequest>(`${T(tid)}/my-link-requests`, "POST", body),
  withdrawLink: (tid: string, id: string) => send<LinkRequest>(`${T(tid)}/my-link-requests/${enc(id)}/withdraw`, "POST"),
  linkQueue: (tid: string, sid: string, status: LinkStatus | null = "pending") =>
    request<LinkReview[]>(`${S(tid, sid)}/link-requests${qs({ status })}`),
  approveLink: (tid: string, sid: string, id: string, body: { method: VerificationMethod; note?: string | null }) =>
    send<LinkReview>(`${S(tid, sid)}/link-requests/${enc(id)}/approve`, "POST", body),
  rejectLink: (tid: string, sid: string, id: string, reason: string) =>
    send<LinkReview>(`${S(tid, sid)}/link-requests/${enc(id)}/reject`, "POST", { reason }),
  // Conversations, for both sides
  conversations: (tid: string) => request<Conversation[]>(`${T(tid)}/conversations`),
  messages: (tid: string, id: string) => request<ConversationMessage[]>(`${T(tid)}/conversations/${enc(id)}/messages`),
  reply: (tid: string, id: string, body: string) => send<ConversationMessage>(`${T(tid)}/conversations/${enc(id)}/messages`, "POST", { body }),
  close: (tid: string, id: string) => send<Conversation>(`${T(tid)}/conversations/${enc(id)}/close`, "POST"),
};

// --- Web Push in the browser -------------------------------------------------------------

/** The application server key as the bytes PushManager.subscribe wants. */
export function base64UrlToBytes(value: string): Uint8Array<ArrayBuffer> {
  const padded = value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (value.length % 4)) % 4);
  const raw = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export function pushSupported(): boolean {
  return typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

/**
 * Asks the browser for permission, subscribes it with the server's public key and registers
 * the subscription with the API. Returns null when the person declined.
 */
export async function enablePush(tid: string, label: string): Promise<PushSubscription | null> {
  const config = await notify.pushConfig(tid);
  if (!config.enabled || !config.vapid_public_key) throw new Error("push_unavailable");
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return null;
  const registration = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  await navigator.serviceWorker.ready;
  const sub =
    (await registration.pushManager.getSubscription()) ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: base64UrlToBytes(config.vapid_public_key),
    }));
  const json = sub.toJSON() as { endpoint?: string; keys?: { p256dh?: string; auth?: string } };
  if (!json.endpoint || !json.keys?.p256dh || !json.keys.auth) throw new Error("push_unavailable");
  return notify.subscribePush(tid, { endpoint: json.endpoint, keys: { p256dh: json.keys.p256dh, auth: json.keys.auth }, label });
}
