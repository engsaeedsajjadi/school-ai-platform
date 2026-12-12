// Client for safeguarding (spec v2 §21.4, §4.1 Counselor): safety reports that any member files
// with a school, the school's review queue, and counselors' private notes about students.
// The API decides who may see what; the page only shows it.

import { request } from "./api";

export const REPORT_CATEGORIES = [
  "bullying",
  "harassment",
  "inappropriate_content",
  "unknown_contact",
  "wellbeing_concern",
  "other",
] as const;
export type ReportCategory = (typeof REPORT_CATEGORIES)[number];
export const REPORT_CONTEXTS = ["live_class", "conversation", "ai_tutor", "content", "school", "other"] as const;
export type ReportContext = (typeof REPORT_CONTEXTS)[number];
export type ReportStatus = "open" | "in_review" | "resolved" | "dismissed";

export type MyReport = {
  id: string;
  school_id: string;
  category: ReportCategory;
  context: ReportContext;
  status: ReportStatus;
  created_at: string;
  handled_at: string | null;
};
export type Report = MyReport & {
  reporter_user_id: string;
  reporter_name: string;
  subject_user_id: string | null;
  subject_name: string | null;
  context_ref: string | null;
  description: string;
  handled_by_user_id: string | null;
  resolution: string | null;
};
export type ReportInput = {
  school_id: string;
  category: ReportCategory;
  context: ReportContext;
  context_ref?: string | null;
  subject_user_id?: string | null;
  description: string;
};
export type CounselingNote = {
  id: string;
  student_user_id: string;
  author_user_id: string;
  author_name: string;
  body: string;
  follow_up_on: string | null;
  created_at: string;
};

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const S = (tid: string, sid: string) => `${T(tid)}/schools/${enc(sid)}`;

function send<R>(path: string, body: unknown): Promise<R> {
  return request<R>(path, { method: "POST", body: JSON.stringify(body) });
}

export const safeguarding = {
  file: (tid: string, body: ReportInput) => send<MyReport>(`${T(tid)}/safety-reports`, body),
  mine: (tid: string) => request<MyReport[]>(`${T(tid)}/my-safety-reports`),
  queue: (tid: string, sid: string, status: ReportStatus | null) =>
    request<Report[]>(`${S(tid, sid)}/safety-reports${status ? `?status=${status}` : ""}`),
  decide: (tid: string, sid: string, id: string, body: { status: Exclude<ReportStatus, "open">; resolution: string | null }) =>
    send<Report>(`${S(tid, sid)}/safety-reports/${enc(id)}/decision`, body),
  notes: (tid: string, sid: string, student: string) =>
    request<CounselingNote[]>(`${S(tid, sid)}/students/${enc(student)}/counseling-notes`),
  addNote: (tid: string, sid: string, student: string, body: { body: string; follow_up_on: string | null }) =>
    send<CounselingNote>(`${S(tid, sid)}/students/${enc(student)}/counseling-notes`, body),
};
