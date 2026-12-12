// Erasure of a member's personal data on request, and the retention policy (REM-014, D-109).
// Organization owners and admins schedule an erasure; it runs after a grace period in which it
// can be cancelled. The API decides who may do this and what is removed or kept.

import { request } from "./api";

export type ErasureStatus = "scheduled" | "completed" | "cancelled" | "failed";
export type Erasure = {
  id: string;
  user_id: string;
  display_name: string;
  status: ErasureStatus;
  reason: string;
  requested_by_user_id: string | null;
  run_after: string;
  finished_at: string | null;
  created_at: string;
  report: Record<string, number | string[]> | null;
  error_code: string | null;
};
export type PrivacyPolicy = {
  erasure_grace_days: number;
  retention: { data: string; days: number }[];
  kept: string[];
};

const enc = encodeURIComponent;
const P = (tid: string) => `/tenants/${enc(tid)}/privacy`;

export const privacy = {
  policy: (tid: string) => request<PrivacyPolicy>(`${P(tid)}/policy`),
  list: (tid: string) => request<Erasure[]>(`${P(tid)}/erasures`),
  schedule: (tid: string, body: { user_id: string; reason: string; confirm_email: string }) =>
    request<Erasure>(`${P(tid)}/erasures`, { method: "POST", body: JSON.stringify(body) }),
  cancel: (tid: string, id: string) => request<Erasure>(`${P(tid)}/erasures/${enc(id)}/cancel`, { method: "POST" }),
};

/** Sum of the rows a completed erasure removed or rewrote (the report has counts only). */
export function changedRows(report: Erasure["report"]): number {
  if (!report) return 0;
  return Object.entries(report).reduce((n, [k, v]) => (k === "kept" || typeof v !== "number" ? n : n + v), 0);
}
