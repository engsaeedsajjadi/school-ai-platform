// Client for phase 10 (ADR-0022): adaptive learning. The learner's own picture and reviews,
// a teacher's view of a class and of one learner (with the teacher's corrections), the
// school's quality report, unit prerequisites, and the plain summary a guardian reads. The
// API decides who sees what and never sends a need-for-support label to a learner or a
// guardian (D-77); the page only shows what it gets.

import { request } from "./api";

export type UnitStatus = "not_started" | "insufficient_data" | "learning" | "developing" | "mastered";
export type RecKind = "teacher" | "prerequisite" | "remedial" | "review" | "practice" | "next_content";
export type RecStatus = "open" | "done" | "dismissed" | "overridden" | "expired";
export type Level = "insufficient_data" | "none" | "watch" | "support";
export type Rating = "again" | "hard" | "good" | "easy";
export const RATINGS: Rating[] = ["again", "hard", "good", "easy"];

export type ContentRef = { id: string; title: string; kind: string; completed: boolean };
export type UnitState = {
  unit_id: string;
  title: string;
  position: number;
  status: UnitStatus;
  mastery: number | null;
  confidence: number;
  evidence_count: number;
  attempts: number;
  last_evidence_at: string | null;
  review_due_at: string | null;
  prerequisite_unit_ids: string[];
};
export type CourseState = { course_id: string; title: string; subject_name: string; units: UnitState[] };
export type Recommendation = {
  id: string;
  student_user_id: string;
  kind: RecKind;
  unit_id: string;
  unit_title: string;
  course_title: string;
  reason_code: string;
  reason_params: Record<string, unknown>;
  difficulty: "easy" | "medium" | "hard" | null;
  contents: ContentRef[];
  prerequisite_unit_title: string | null;
  confidence: number;
  status: RecStatus;
  note: string | null;
  by_teacher: boolean;
  created_at: string;
  decided_at: string | null;
};
export type Review = {
  id: string;
  unit_id: string;
  unit_title: string;
  course_title: string;
  due_at: string;
  interval_days: number;
  repetitions: number;
  lapses: number;
  state: "learning" | "review" | "relearning";
};
export type Override = { level: "none" | "watch" | "support"; note: string | null; by_name: string; at: string };
export type Reason = { code: string } & Record<string, unknown>;
export type Mistake = { kind: string; count: number } & Record<string, unknown>;
export type Profile = {
  intervention: Level | null;
  engine_intervention: Level | null;
  reasons: Reason[] | null;
  override: Override | null;
  recurring_mistakes: Mistake[];
  recent_mean: number | null;
  previous_mean: number | null;
  declining: boolean;
  units_mastered_30d: number;
  review_retention: number | null;
  reviews_30d: number;
  attendance_rate_30d: number | null;
  contents_completed: number;
  evidence_count: number;
  computed_at: string;
};
export type Learning = {
  school_id: string;
  student_user_id: string;
  student_name: string;
  courses: CourseState[];
  recommendations: Recommendation[];
  reviews_due: Review[];
  reviews_upcoming: Review[];
  profile: Profile;
};
export type ClassStudent = {
  student_user_id: string;
  name: string;
  units: Record<string, UnitState>;
  intervention: Level;
  engine_intervention: Level;
  reasons: Reason[];
  override: Override | null;
  declining: boolean;
  open_recommendations: number;
};
export type HardUnit = { unit_id: string; title: string; learners_with_evidence: number; learning: number; mean_mastery: number | null };
export type ClassSuggestion = {
  kind: "reteach" | "group_practice";
  unit_id: string;
  unit_title: string;
  student_user_ids: string[];
  contents: ContentRef[];
};
export type ClassInsight = {
  classroom_id: string;
  classroom_name: string;
  subject_id: string;
  subject_name: string;
  course_id: string | null;
  course_title: string | null;
  units: UnitState[];
  students: ClassStudent[];
  hard_units: HardUnit[];
  suggestions: ClassSuggestion[];
  computed_at: string | null;
};
export type ChildLearning = {
  student_user_id: string;
  trend: "improving" | "steady" | "declining" | "unknown";
  strengths: string[];
  focus: string[];
  suggestions: string[];
  reviews_due: number;
  teacher_watching: boolean;
  computed_at: string | null;
};
export type OutcomeRow = {
  kind: RecKind;
  total: number;
  done: number;
  dismissed: number;
  overridden: number;
  expired: number;
  open: number;
  mastery_change_done: number | null;
  mastery_change_not_done: number | null;
};
export type GroupRate = { group: string; learners: number; flagged: number; rate: number | null };
export type Quality = {
  school_id: string;
  learners: number;
  outcomes: OutcomeRow[];
  acceptance_rate: number | null;
  teacher_overrides: number;
  overrides_lowering: number;
  overrides_raising: number;
  flags_reviewed: number;
  flags_confirmed: number;
  flag_precision: number | null;
  insufficient_data_share: number | null;
  by_classroom: GroupRate[];
  max_rate_ratio: number | null;
  min_group_size: number;
  review_retention: number | null;
};

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const S = (tid: string, sid: string) => `${T(tid)}/schools/${enc(sid)}`;
const L = (tid: string, sid: string, student: string) => `${S(tid, sid)}/learners/${enc(student)}`;

function send<R>(path: string, method: string, body?: unknown): Promise<R> {
  return request<R>(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
}

export const learning = {
  mine: (tid: string) => request<Learning[]>(`${T(tid)}/my-learning`),
  review: (tid: string, reviewId: string, rating: Rating) =>
    send<Review>(`${T(tid)}/my-learning/reviews/${enc(reviewId)}`, "POST", { rating }),
  learner: (tid: string, sid: string, student: string) => request<Learning>(`${L(tid, sid, student)}/learning`),
  suggest: (tid: string, sid: string, student: string, body: { unit_id: string; note: string; content_ids?: string[] }) =>
    send<Recommendation>(`${L(tid, sid, student)}/recommendations`, "POST", body),
  setSupport: (tid: string, sid: string, student: string, body: { level: "none" | "watch" | "support" | null; note?: string | null }) =>
    send<Profile>(`${L(tid, sid, student)}/support`, "PUT", body),
  dismiss: (tid: string, sid: string, recId: string, note: string | null) =>
    send<Recommendation>(`${S(tid, sid)}/recommendations/${enc(recId)}/dismiss`, "POST", { note }),
  override: (tid: string, sid: string, recId: string, body: { unit_id: string; note: string; content_ids?: string[] }) =>
    send<Recommendation>(`${S(tid, sid)}/recommendations/${enc(recId)}/override`, "POST", body),
  classInsight: (tid: string, sid: string, classroomId: string, subjectId: string) =>
    request<ClassInsight>(`${S(tid, sid)}/classrooms/${enc(classroomId)}/learning?subject_id=${enc(subjectId)}`),
  recompute: (tid: string, sid: string, classroomId: string) =>
    send<{ students: number }>(`${S(tid, sid)}/classrooms/${enc(classroomId)}/learning/recompute`, "POST"),
  quality: (tid: string, sid: string) => request<Quality>(`${S(tid, sid)}/learning/quality`),
  prerequisites: (tid: string, sid: string, unitId: string) =>
    request<{ unit_id: string; prerequisite_unit_ids: string[] }>(`${S(tid, sid)}/units/${enc(unitId)}/prerequisites`),
  setPrerequisites: (tid: string, sid: string, unitId: string, ids: string[]) =>
    send<{ unit_id: string; prerequisite_unit_ids: string[] }>(`${S(tid, sid)}/units/${enc(unitId)}/prerequisites`, "PUT", {
      prerequisite_unit_ids: ids,
    }),
  child: (tid: string, student: string) => request<ChildLearning[]>(`${T(tid)}/my-children/${enc(student)}/learning`),
};

/** A share 0..1 as a whole percent, or null when there is nothing to show. */
export function percent(v: number | null | undefined): number | null {
  return v === null || v === undefined ? null : Math.round(v * 100);
}
