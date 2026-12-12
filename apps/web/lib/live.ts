// Client for the live classroom control plane (phase 7, ADR-0019). The Core API is the only
// source of truth: it issues the LiveKit join token, keeps chat, polls, hands, the whiteboard
// and attendance in PostgreSQL, and only nudges clients over LiveKit data messages.

import { publicRequest, request } from "./api";

export type LiveStatus = "scheduled" | "live" | "ended" | "cancelled";
export type LiveRole = "host" | "moderator" | "student";
export type LiveQuality = "excellent" | "good" | "poor" | "lost";
export type LiveSource = "camera" | "microphone" | "screen_share";

export type LiveSession = {
  id: string;
  school_id: string;
  teacher_assignment_id: string;
  classroom_id: string;
  classroom_name: string;
  subject_name: string;
  teacher_user_id: string;
  teacher_name: string;
  title: string;
  description: string | null;
  status: LiveStatus;
  scheduled_start_at: string;
  scheduled_end_at: string;
  started_at: string | null;
  ended_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  everyone_in_class: boolean;
  chat_enabled: boolean;
  students_can_unmute: boolean;
  students_can_video: boolean;
  recording_allowed: boolean;
  max_participants: number;
  private_chat_enabled: boolean;
  students_can_share_files: boolean;
  guests_allowed: boolean;
  row_version: number;
  participant_count: number;
  connected_count: number;
  can_moderate: boolean;
};

export type LiveSessionInput = {
  teacher_assignment_id: string;
  title: string;
  description?: string | null;
  scheduled_start_at: string;
  scheduled_end_at: string;
  student_user_ids?: string[] | null;
  chat_enabled?: boolean;
  students_can_unmute?: boolean;
  students_can_video?: boolean;
  recording_allowed?: boolean;
  max_participants?: number;
  private_chat_enabled?: boolean;
  students_can_share_files?: boolean;
  guests_allowed?: boolean;
};

export type LiveSessionPatch = Partial<Omit<LiveSessionInput, "teacher_assignment_id" | "student_user_ids">> & {
  row_version: number;
};

export type LiveParticipant = {
  id: string;
  user_id: string;
  display_name: string;
  role: LiveRole;
  status: "allowed" | "removed";
  can_unmute: boolean;
  can_video: boolean;
  can_share_screen: boolean;
  can_draw: boolean;
  connected: boolean;
  assigned_room_id: string | null;
  current_room_id: string | null;
  first_joined_at: string | null;
  last_left_at: string | null;
  attended_seconds: number;
  join_count: number;
  last_quality: LiveQuality | null;
};

export type ParticipantPatch = Partial<Pick<LiveParticipant, "can_unmute" | "can_video" | "can_share_screen" | "can_draw">>;

export type AttendanceRow = {
  participant_id: string | null;
  user_id: string;
  display_name: string;
  role: LiveRole;
  status: "present" | "absent" | "removed";
  attended_seconds: number;
  attended_percent: number;
  first_joined_at: string | null;
  last_left_at: string | null;
  join_count: number;
};

export type Attendance = {
  session_id: string;
  status: LiveStatus;
  started_at: string | null;
  ended_at: string | null;
  class_seconds: number;
  rows: AttendanceRow[];
};

export type JoinInfo = {
  url: string;
  token: string;
  expires_at: string;
  room_name: string;
  room_id: string;
  room_kind: "main" | "breakout";
  identity: string;
  role: LiveRole;
  sources: LiveSource[];
};

export type MessageKind = "chat" | "question" | "announcement" | "private";
export type LiveMessage = {
  id: string;
  kind: MessageKind;
  body: string | null;
  hidden: boolean;
  sender_participant_id: string;
  sender_name: string;
  sender_role: LiveRole;
  created_at: string;
  answered_at: string | null;
  recipient_participant_id?: string | null;
  recipient_name?: string | null;
};

export type LiveFile = {
  id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  uploader_participant_id: string;
  uploader_name: string;
  uploader_role: LiveRole;
  created_at: string;
  can_delete: boolean;
};

export type GuestStatus = "waiting" | "admitted" | "denied" | "removed";
export type LiveGuest = {
  id: string;
  display_name: string;
  status: GuestStatus;
  invite_label: string;
  connected: boolean;
  can_unmute: boolean;
  can_video: boolean;
  created_at: string;
  decided_at: string | null;
};
export type GuestInvite = {
  id: string;
  label: string;
  expires_at: string;
  max_uses: number;
  uses: number;
  revoked: boolean;
  created_at: string;
};
export type GuestInviteCreated = GuestInvite & { token: string };
export type GuestSelf = {
  guest_id: string;
  status: GuestStatus;
  session_title: string;
  session_status: LiveStatus;
  display_name: string;
};
export type GuestJoin = { url: string; token: string; expires_at: string; identity: string; sources: LiveSource[] };

export type PollVisibility = "live" | "after_close" | "hidden";
export type Poll = {
  id: string;
  question: string;
  multiple: boolean;
  status: "draft" | "open" | "closed";
  results_visibility: PollVisibility;
  options: { id: string; text: string; votes: number | null }[];
  my_option_ids: string[];
  voters: number | null;
  created_at: string;
};
export type PollInput = {
  question: string;
  options: string[];
  multiple?: boolean;
  results_visibility?: PollVisibility;
  open_now?: boolean;
};

export type Hand = { participant_id: string; display_name: string; raised_at: string };

export type StrokeData = { points: [number, number][]; color: string; width: number; tool: "pen" | "highlighter" };
export type WhiteboardOp = {
  seq: number;
  kind: "stroke" | "erase" | "clear";
  data: Partial<StrokeData> & { seq?: number };
  author_participant_id: string;
  created_at: string;
};
export type Whiteboard = { seq: number; ops: WhiteboardOp[]; reset: boolean };

export type LiveRoom = {
  id: string;
  kind: "main" | "breakout";
  name: string;
  status: "open" | "closed";
  participant_ids: string[];
};

export type LiveMe = {
  participant_id: string;
  role: LiveRole;
  can_moderate: boolean;
  can_draw: boolean;
  sources: LiveSource[];
  assigned_room_id: string | null;
  hand_raised: boolean;
};

export type LiveState = {
  session: LiveSession;
  me: LiveMe;
  participants: LiveParticipant[];
  rooms: LiveRoom[];
  messages: LiveMessage[];
  polls: Poll[];
  hands: Hand[];
  whiteboard_seq: number;
  recording: boolean;
  files?: LiveFile[];
  guests?: LiveGuest[];
};

export type MyLiveSession = {
  id: string;
  school_id: string;
  title: string;
  classroom_name: string;
  subject_name: string;
  teacher_name: string;
  status: LiveStatus;
  scheduled_start_at: string;
  scheduled_end_at: string;
  started_at: string | null;
  role: LiveRole;
  can_join: boolean;
};

export type Recording = {
  id: string;
  status: "starting" | "active" | "ending" | "complete" | "failed" | "deleted";
  started_at: string | null;
  ended_at: string | null;
  size_bytes: number | null;
  duration_seconds: number | null;
  retain_until: string;
  started_by_user_id: string | null;
};

export type RecordingReadiness = { can_start: boolean; reasons: string[]; students_without_consent: number };
export type RecordingConsent = {
  user_id: string;
  decision: "granted" | "withdrawn" | null;
  decided_at: string | null;
  policy_version: string;
};

/** Topic of the API's data messages; every other topic (and every peer) is ignored. */
export const SIGNAL_TOPIC = "school.v1";
export type SignalKind = "session" | "participants" | "chat" | "polls" | "hands" | "whiteboard" | "rooms" | "recording" | "files" | "guests";
const KINDS = new Set<SignalKind>(["session", "participants", "chat", "polls", "hands", "whiteboard", "rooms", "recording", "files", "guests"]);

/**
 * Parse a data message from the server. Only the shape {t, s, at} with a known kind for this
 * session is accepted, so nothing a peer could inject changes what the client does beyond
 * re-reading state it is allowed to read anyway.
 */
export function parseSignal(payload: Uint8Array, sessionId: string): SignalKind | null {
  try {
    const v = JSON.parse(new TextDecoder().decode(payload)) as { t?: unknown; s?: unknown };
    if (typeof v.t !== "string" || v.s !== sessionId || !KINDS.has(v.t as SignalKind)) return null;
    return v.t as SignalKind;
  } catch {
    return null;
  }
}

/** A random id for idempotent message posts (8-64 of [A-Za-z0-9_-]). */
export function clientId(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const S = (tid: string, sid: string, id?: string) =>
  `${T(tid)}/schools/${enc(sid)}/live-sessions${id ? `/${enc(id)}` : ""}`;
const M = (tid: string, id: string) => `${T(tid)}/live-sessions/${enc(id)}`;

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: "POST", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
}

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const text = q.toString();
  return text ? `?${text}` : "";
}

export const live = {
  // Staff (teachers of the class, school academic admins)
  list: (tid: string, sid: string, filters: { classroom_id?: string; status?: LiveStatus } = {}) =>
    request<LiveSession[]>(`${S(tid, sid)}${qs(filters)}`),
  create: (tid: string, sid: string, input: LiveSessionInput) => post<LiveSession>(S(tid, sid), input),
  get: (tid: string, sid: string, id: string) => request<LiveSession>(S(tid, sid, id)),
  update: (tid: string, sid: string, id: string, patch: LiveSessionPatch) =>
    request<LiveSession>(S(tid, sid, id), { method: "PATCH", body: JSON.stringify(patch) }),
  start: (tid: string, sid: string, id: string) => post<LiveSession>(`${S(tid, sid, id)}/start`),
  end: (tid: string, sid: string, id: string) => post<LiveSession>(`${S(tid, sid, id)}/end`),
  cancel: (tid: string, sid: string, id: string, reason: string | null) =>
    post<LiveSession>(`${S(tid, sid, id)}/cancel`, { reason }),
  participants: (tid: string, sid: string, id: string) => request<LiveParticipant[]>(`${S(tid, sid, id)}/participants`),
  addStudents: (tid: string, sid: string, id: string, studentUserIds: string[]) =>
    post<LiveParticipant[]>(`${S(tid, sid, id)}/participants`, { student_user_ids: studentUserIds }),
  updateParticipant: (tid: string, sid: string, id: string, pid: string, patch: ParticipantPatch) =>
    request<LiveParticipant>(`${S(tid, sid, id)}/participants/${enc(pid)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  mute: (tid: string, sid: string, id: string, pid: string, source: LiveSource = "microphone") =>
    post<void>(`${S(tid, sid, id)}/participants/${enc(pid)}/mute`, { source }),
  remove: (tid: string, sid: string, id: string, pid: string) =>
    post<LiveParticipant>(`${S(tid, sid, id)}/participants/${enc(pid)}/remove`),
  restore: (tid: string, sid: string, id: string, pid: string) =>
    post<LiveParticipant>(`${S(tid, sid, id)}/participants/${enc(pid)}/restore`),
  attendance: (tid: string, sid: string, id: string) => request<Attendance>(`${S(tid, sid, id)}/attendance`),
  recordingReadiness: (tid: string, sid: string, id: string) =>
    request<RecordingReadiness>(`${S(tid, sid, id)}/recording-readiness`),
  recordings: (tid: string, sid: string, id: string) => request<Recording[]>(`${S(tid, sid, id)}/recordings`),
  startRecording: (tid: string, sid: string, id: string) => post<Recording>(`${S(tid, sid, id)}/recordings`),
  stopRecording: (tid: string, sid: string, id: string, rid: string) =>
    post<Recording>(`${S(tid, sid, id)}/recordings/${enc(rid)}/stop`),
  recordingLink: (tid: string, sid: string, id: string, rid: string) =>
    request<{ url: string; expires_at: string }>(`${S(tid, sid, id)}/recordings/${enc(rid)}/link`),
  deleteRecording: (tid: string, sid: string, id: string, rid: string) =>
    request<void>(`${S(tid, sid, id)}/recordings/${enc(rid)}`, { method: "DELETE" }),

  // Every participant (moderation calls are checked by the API)
  mine: (tid: string, includePast = false) =>
    request<MyLiveSession[]>(`${T(tid)}/my-live-sessions${qs({ include_past: includePast || undefined })}`),
  join: (tid: string, id: string) => post<JoinInfo>(`${M(tid, id)}/join`),
  state: (tid: string, id: string) => request<LiveState>(`${M(tid, id)}/state`),
  quality: (tid: string, id: string, quality: LiveQuality) => post<void>(`${M(tid, id)}/quality`, { quality }),
  messages: (tid: string, id: string, kind?: MessageKind) => request<LiveMessage[]>(`${M(tid, id)}/messages${qs({ kind })}`),
  send: (tid: string, id: string, kind: MessageKind, body: string, clientMsgId = clientId()) =>
    post<LiveMessage>(`${M(tid, id)}/messages`, { kind, body, client_msg_id: clientMsgId }),
  /** A private message; one end is always a member of staff (the API refuses the rest). */
  sendPrivate: (tid: string, id: string, recipientId: string, body: string, clientMsgId = clientId()) =>
    post<LiveMessage>(`${M(tid, id)}/messages`, { kind: "private", body, client_msg_id: clientMsgId, recipient_participant_id: recipientId }),
  reviewPrivate: (tid: string, sid: string, id: string) => request<LiveMessage[]>(`${S(tid, sid, id)}/private-messages`),
  files: (tid: string, id: string) => request<LiveFile[]>(`${M(tid, id)}/files`),
  uploadFile: (tid: string, id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<LiveFile>(`${M(tid, id)}/files`, { method: "POST", body: form });
  },
  fileLink: (tid: string, id: string, fid: string) => post<{ url: string; expires_at: string }>(`${M(tid, id)}/files/${enc(fid)}/link`),
  deleteFile: (tid: string, id: string, fid: string) => request<void>(`${M(tid, id)}/files/${enc(fid)}`, { method: "DELETE" }),
  guestInvites: (tid: string, id: string) => request<GuestInvite[]>(`${M(tid, id)}/guest-invites`),
  createGuestInvite: (tid: string, id: string, input: { label: string; expires_in_minutes?: number; max_uses?: number }) =>
    post<GuestInviteCreated>(`${M(tid, id)}/guest-invites`, input),
  revokeGuestInvite: (tid: string, id: string, iid: string) => post<GuestInvite>(`${M(tid, id)}/guest-invites/${enc(iid)}/revoke`),
  guests: (tid: string, id: string) => request<LiveGuest[]>(`${M(tid, id)}/guests`),
  decideGuest: (tid: string, id: string, gid: string, decision: "admit" | "deny" | "remove", media = { can_unmute: true, can_video: true }) =>
    post<LiveGuest>(`${M(tid, id)}/guests/${enc(gid)}/decision`, { decision, ...media }),
  hide: (tid: string, id: string, mid: string) => post<LiveMessage>(`${M(tid, id)}/messages/${enc(mid)}/hide`),
  answered: (tid: string, id: string, mid: string) => post<LiveMessage>(`${M(tid, id)}/messages/${enc(mid)}/answered`),
  polls: (tid: string, id: string) => request<Poll[]>(`${M(tid, id)}/polls`),
  createPoll: (tid: string, id: string, input: PollInput) => post<Poll>(`${M(tid, id)}/polls`, input),
  openPoll: (tid: string, id: string, pid: string) => post<Poll>(`${M(tid, id)}/polls/${enc(pid)}/open`),
  closePoll: (tid: string, id: string, pid: string) => post<Poll>(`${M(tid, id)}/polls/${enc(pid)}/close`),
  vote: (tid: string, id: string, pid: string, optionIds: string[]) =>
    post<Poll>(`${M(tid, id)}/polls/${enc(pid)}/vote`, { option_ids: optionIds }),
  hands: (tid: string, id: string) => request<Hand[]>(`${M(tid, id)}/hands`),
  raiseHand: (tid: string, id: string) => post<Hand[]>(`${M(tid, id)}/hands`),
  lowerHand: (tid: string, id: string, participantId?: string) =>
    request<Hand[]>(`${M(tid, id)}/hands${qs({ participant_id: participantId })}`, { method: "DELETE" }),
  whiteboard: (tid: string, id: string, afterSeq?: number) => request<Whiteboard>(`${M(tid, id)}/whiteboard${qs({ after_seq: afterSeq })}`),
  draw: (tid: string, id: string, op: { kind: "stroke" | "erase" | "clear"; data?: Record<string, unknown>; after_seq?: number }) =>
    post<Whiteboard>(`${M(tid, id)}/whiteboard`, { data: {}, ...op }),
  openBreakouts: (tid: string, id: string, rooms: { name: string; participant_ids: string[] }[]) =>
    post<LiveRoom[]>(`${M(tid, id)}/breakouts`, { rooms }),
  closeBreakouts: (tid: string, id: string) => request<LiveRoom[]>(`${M(tid, id)}/breakouts`, { method: "DELETE" }),
  consent: (tid: string, id: string) => request<RecordingConsent>(`${M(tid, id)}/recording-consent`),
  /** policyVersion is the one the API returned with the notice the person read. */
  setConsent: (tid: string, id: string, decision: "granted" | "withdrawn", policyVersion: string) =>
    post<RecordingConsent>(`${M(tid, id)}/recording-consent`, { decision, policy_version: policyVersion }),
};

/** Fold whiteboard ops into the strokes that are still visible, in drawing order. */
export function visibleStrokes(ops: WhiteboardOp[]): { seq: number; data: StrokeData }[] {
  const strokes = new Map<number, StrokeData>();
  for (const op of ops) {
    if (op.kind === "clear") strokes.clear();
    else if (op.kind === "erase" && typeof op.data.seq === "number") strokes.delete(op.data.seq);
    else if (op.kind === "stroke" && Array.isArray(op.data.points)) strokes.set(op.seq, op.data as StrokeData);
  }
  return [...strokes.entries()].sort((a, b) => a[0] - b[0]).map(([seq, data]) => ({ seq, data }));
}

/** LiveKit's disconnect reasons this client tells apart (protocol enum values). */
export const DISCONNECT = {
  clientInitiated: 1,
  duplicateIdentity: 2,
  participantRemoved: 4,
  roomDeleted: 5,
} as const;

export type RejoinPlan = "stop" | "removed" | "duplicate" | "refresh" | "retry";

/**
 * What to do after the media connection dropped. LiveKit already retries transient network
 * loss itself (the Reconnecting/Reconnected events); this runs only once it gave up.
 */
export function rejoinPlan(reason: number | undefined): RejoinPlan {
  switch (reason) {
    case DISCONNECT.clientInitiated:
      return "stop";
    case DISCONNECT.participantRemoved:
      return "removed";
    case DISCONNECT.duplicateIdentity:
      return "duplicate";
    case DISCONNECT.roomDeleted:
      // The class ended, or a breakout room closed: re-read the state to know which.
      return "refresh";
    default:
      return "retry";
  }
}

/** Backoff before the n-th rejoin attempt (0-based): 1, 2, 4 … capped at 30 seconds. */
export function rejoinDelay(attempt: number): number {
  return Math.min(30_000, 1000 * 2 ** Math.max(0, attempt));
}

export const MAX_REJOIN_ATTEMPTS = 8;

/** Merge a whiteboard read into the ops a client holds (a reset replaces them). */
export function mergeBoard(held: WhiteboardOp[], read: Whiteboard): WhiteboardOp[] {
  if (read.reset) return read.ops;
  const last = held.length > 0 ? held[held.length - 1]!.seq : 0;
  return [...held, ...read.ops.filter((o) => o.seq > last)];
}

/** The room a participant belongs in now: their open breakout room, else the main room. */
export function targetRoomId(state: Pick<LiveState, "me" | "rooms">): string | null {
  const open = state.rooms.filter((r) => r.status === "open");
  const assigned = open.find((r) => r.id === state.me.assigned_room_id);
  return (assigned ?? open.find((r) => r.kind === "main"))?.id ?? null;
}

/** The link a guest opens. The secret goes after "#", so it never reaches a server log or a
 * Referer header; the guest page reads it in the browser. */
export function guestLink(origin: string, token: string): string {
  return `${origin}/live-guest#${token}`;
}

/** Calls of a guest, who has no account: the credential is the X-Live-Guest-Token header. */
export const liveGuest = {
  request: (inviteToken: string, displayName: string) =>
    publicRequest<GuestSelf & { guest_token: string }>("/live-guest/requests", {
      method: "POST",
      body: JSON.stringify({ invite_token: inviteToken, display_name: displayName }),
    }),
  me: (guestToken: string) => publicRequest<GuestSelf>("/live-guest/me", { headers: { "X-Live-Guest-Token": guestToken } }),
  join: (guestToken: string) =>
    publicRequest<GuestJoin>("/live-guest/join", { method: "POST", headers: { "X-Live-Guest-Token": guestToken } }),
};
