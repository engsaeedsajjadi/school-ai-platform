// Student transfers between schools of one organization (REM-011, spec v2 §5.5). The old
// school asks; the receiving school accepts (optionally straight into a class) or rejects;
// the old school may withdraw while it waits. The API decides who may do what.

import { request } from "./api";

export type TransferStatus = "requested" | "accepted" | "rejected" | "cancelled";
export type Transfer = {
  id: string;
  student_user_id: string;
  student_name: string;
  from_school_id: string;
  from_school_name: string;
  to_school_id: string;
  to_school_name: string;
  status: TransferStatus;
  reason: string;
  requested_by_name: string | null;
  created_at: string;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
  ended_enrollments: number | null;
  target_classroom_id: string | null;
  can_decide: boolean;
  can_cancel: boolean;
};

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const post = <R,>(path: string, body?: unknown) =>
  request<R>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const transfers = {
  list: (tid: string, status: TransferStatus | null = null) =>
    request<Transfer[]>(`${T(tid)}/transfers${status ? `?status=${status}` : ""}`),
  request: (tid: string, fromSchool: string, body: { student_user_id: string; to_school_id: string; reason: string }) =>
    post<Transfer>(`${T(tid)}/schools/${enc(fromSchool)}/transfers`, body),
  accept: (tid: string, id: string, body: { classroom_id: string | null; note: string | null }) =>
    post<Transfer>(`${T(tid)}/transfers/${enc(id)}/accept`, body),
  reject: (tid: string, id: string, note: string) => post<Transfer>(`${T(tid)}/transfers/${enc(id)}/reject`, { note }),
  cancel: (tid: string, id: string) => post<Transfer>(`${T(tid)}/transfers/${enc(id)}/cancel`),
};
