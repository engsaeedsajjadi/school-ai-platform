// Client for phase 9 (ADR-0021): the learner's tutor, the teacher's drafts, essay feedback,
// the organization's AI policy and usage, and the school's knowledge index. The API decides
// who may use what and redacts what leaves the server; the page only shows the answers.

import { request, requestFile } from "./api";

export type TutorMode = "explain" | "hint" | "solve_steps" | "check_mistake" | "practice";
export const TUTOR_MODES: TutorMode[] = ["explain", "hint", "solve_steps", "check_mistake", "practice"];

export type DraftKind =
  | "lesson_plan"
  | "activities"
  | "questions"
  | "exam_outline"
  | "summary"
  | "flashcards"
  | "key_points"
  | "classify"
  | "remedial_plan"
  | "class_report";
export const DRAFT_KINDS: DraftKind[] = [
  "lesson_plan",
  "activities",
  "questions",
  "exam_outline",
  "summary",
  "flashcards",
  "key_points",
  "classify",
  "remedial_plan",
  "class_report",
];
/** Kinds that read an exam's aggregate results instead of material. */
export const EXAM_KINDS: DraftKind[] = ["class_report", "remedial_plan"];
export type DraftQuestionKind = "single_choice" | "multi_choice" | "true_false" | "short_answer" | "essay";

export type StatusReason = "disabled" | "not_configured" | "tutor_disabled" | "not_a_learner" | "consent_required" | "exam_in_progress";
export type AIProvider = { slot: "primary" | "fallback" | "embedding"; provider: string; model: string; external: boolean; usable: boolean };
export type AIStatus = {
  enabled: boolean;
  configured: boolean;
  providers: AIProvider[];
  tutor_available: boolean;
  reason: StatusReason | null;
  assistant_available: boolean;
};

export type Policy = {
  enabled: boolean;
  tutor_enabled: boolean;
  allow_external: boolean;
  block_during_exams: boolean;
  consent_required_under_age: number;
  student_daily_tokens: number;
  staff_daily_tokens: number;
  monthly_budget_usd: string | null;
  updated_at: string | null;
};
export type PolicyUpdate = Partial<Omit<Policy, "updated_at" | "monthly_budget_usd">> & {
  monthly_budget_usd?: number;
  clear_budget?: boolean;
};

export type Citation = { n: number; content_id: string; title: string };
export type Message = {
  id: string;
  role: "user" | "assistant";
  mode: TutorMode;
  content: string;
  citations: Citation[];
  grounded: boolean;
  helpful: boolean | null;
  created_at: string;
};
export type TutorReply = { conversation_id: string; question: Message; answer: Message };
export type Conversation = { id: string; title: string; subject_id: string | null; updated_at: string };
export type ConversationDetail = Conversation & { messages: Message[] };
export type TutorAsk = { message: string; mode: TutorMode; conversation_id?: string | null; content_id?: string | null };

export type DraftStatus = "pending" | "ready" | "failed" | "accepted" | "discarded";
export type DraftQuestion = { kind: string; prompt: string; data: Record<string, unknown>; explanation?: string | null; difficulty?: string };
/** The output's shape depends on the kind; the API checks it before a draft is ready. */
export type DraftOutput = {
  markdown?: string;
  cards?: { front: string; back: string }[];
  questions?: DraftQuestion[];
  rejected?: number;
  subject?: string;
  grade_band?: string;
  topics?: string[];
  difficulty?: number | null;
  prerequisites?: string[];
  suggested_points?: number;
  strengths?: string[];
  improvements?: string[];
  feedback_for_student?: string;
};
export type Draft = {
  id: string;
  kind: DraftKind | "essay_feedback";
  status: DraftStatus;
  title: string;
  input: Record<string, unknown>;
  output: DraftOutput | null;
  error_code: string | null;
  created_at: string;
  updated_at: string;
};
export type DraftCreate = {
  kind: DraftKind;
  topic: string;
  material?: string | null;
  content_id?: string | null;
  count?: number;
  question_kind?: DraftQuestionKind | null;
  exam_id?: string | null;
  notes?: string | null;
};

export type UsageRow = { day: string; feature: string; status: string; requests: number; input_tokens: number; output_tokens: number; cost_usd: string };
export type Usage = {
  since: string;
  until: string;
  requests: number;
  learners: number;
  staff: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: string;
  month_cost_usd: string;
  monthly_budget_usd: string | null;
  fallback_requests: number;
  flagged_requests: number;
  rows: UsageRow[];
};

export type KnowledgeRow = {
  content_id: string;
  title: string;
  kind: string;
  status: "pending" | "indexed" | "failed" | "skipped" | null;
  chunk_count: number;
  embedding_model: string | null;
  error_code: string | null;
  indexed_at: string | null;
};

/** Reading images, speech to text and text to speech (REM-007): what the caller may use now. */
export type MediaStatus = { ocr: boolean; stt: boolean; tts: boolean; max_mb: number; tts_max_chars: number };
export type MediaText = { text: string; request_id: string; provider: string };

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const S = (tid: string, sid: string) => `${T(tid)}/schools/${enc(sid)}`;
const D = (tid: string, sid: string) => `${S(tid, sid)}/ai/drafts`;

function send<R>(path: string, method: string, body?: unknown): Promise<R> {
  return request<R>(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
}

export const ai = {
  status: (tid: string) => request<AIStatus>(`${T(tid)}/ai/status`),
  policy: (tid: string) => request<Policy>(`${T(tid)}/ai/policy`),
  updatePolicy: (tid: string, body: PolicyUpdate) => send<Policy>(`${T(tid)}/ai/policy`, "PATCH", body),
  usage: (tid: string, days = 30) => request<Usage>(`${T(tid)}/ai/usage?days=${days}`),

  ask: (tid: string, body: TutorAsk) => send<TutorReply>(`${T(tid)}/ai/tutor`, "POST", body),
  conversations: (tid: string) => request<Conversation[]>(`${T(tid)}/ai/conversations`),
  conversation: (tid: string, id: string) => request<ConversationDetail>(`${T(tid)}/ai/conversations/${enc(id)}`),
  deleteConversation: (tid: string, id: string) => send<void>(`${T(tid)}/ai/conversations/${enc(id)}`, "DELETE"),
  feedback: (tid: string, messageId: string, helpful: boolean | null) =>
    send<Message>(`${T(tid)}/ai/messages/${enc(messageId)}/feedback`, "PUT", { helpful }),

  drafts: (tid: string, sid: string) => request<Draft[]>(D(tid, sid)),
  draft: (tid: string, sid: string, id: string) => request<Draft>(`${D(tid, sid)}/${enc(id)}`),
  createDraft: (tid: string, sid: string, body: DraftCreate) => send<Draft>(D(tid, sid), "POST", body),
  retryDraft: (tid: string, sid: string, id: string) => send<Draft>(`${D(tid, sid)}/${enc(id)}/retry`, "POST"),
  discardDraft: (tid: string, sid: string, id: string) => send<Draft>(`${D(tid, sid)}/${enc(id)}/discard`, "POST"),
  acceptQuestions: (tid: string, sid: string, id: string, body: { bank_id: string; indexes?: number[] | null; points?: number }) =>
    send<{ question_ids: string[] }>(`${D(tid, sid)}/${enc(id)}/accept-questions`, "POST", body),
  essayFeedback: (tid: string, sid: string, examId: string, body: { attempt_id: string; exam_question_id: string; rubric?: string | null }) =>
    send<Draft>(`${S(tid, sid)}/exams/${enc(examId)}/ai/essay-feedback`, "POST", body),

  media: (tid: string) => request<MediaStatus>(`${T(tid)}/ai/media`),
  ocr: (tid: string, image: Blob) => {
    const form = new FormData();
    form.append("file", image, "image");
    return request<MediaText>(`${T(tid)}/ai/ocr`, { method: "POST", body: form });
  },
  transcribe: (tid: string, audio: Blob, language: "fa" | "en" = "fa") => {
    const form = new FormData();
    form.append("file", audio, "voice");
    form.append("language", language);
    return request<MediaText>(`${T(tid)}/ai/transcribe`, { method: "POST", body: form });
  },
  /** The spoken text as audio (WAV or MP3), played from a blob URL. */
  speech: (tid: string, text: string, language: "fa" | "en" = "fa") =>
    requestFile(`${T(tid)}/ai/speech`, { method: "POST", body: JSON.stringify({ text, language }) }),

  knowledge: (tid: string, sid: string) => request<KnowledgeRow[]>(`${S(tid, sid)}/ai/knowledge`),
  /** Answers 202 with no body, so it is read as a file rather than JSON. */
  reindex: async (tid: string, sid: string, contentId: string) => {
    await requestFile(`${S(tid, sid)}/ai/knowledge/${enc(contentId)}/reindex`, { method: "POST" });
  },
};
