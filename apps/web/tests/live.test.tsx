import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { splitIntoRooms } from "@/components/live/LivePanels";
import { LiveSection, validateLiveDraft } from "@/components/tenant/LiveSection";
import { MyLiveSection } from "@/components/tenant/MyLiveSection";
import type { School } from "@/lib/api";
import {
  mergeBoard,
  parseSignal,
  rejoinDelay,
  rejoinPlan,
  targetRoomId,
  visibleStrokes,
  type LiveSession,
  type LiveState,
  type WhiteboardOp,
} from "@/lib/live";

// --- A stand-in for livekit-client: records connects and lets a test fire room events. -----

type Handler = (...args: unknown[]) => void;
const rooms: FakeRoom[] = [];

class FakeRoom {
  handlers = new Map<string, Handler[]>();
  connected: { url: string; token: string } | null = null;
  disconnected = false;
  canPlaybackAudio = true;
  remoteParticipants = new Map();
  localParticipant = {
    identity: "p-me",
    isLocal: true,
    isSpeaking: false,
    isMicrophoneEnabled: false,
    isCameraEnabled: false,
    isScreenShareEnabled: false,
    getTrackPublication: () => undefined,
    setMicrophoneEnabled: vi.fn(async function (this: { isMicrophoneEnabled: boolean }, on: boolean) {
      this.isMicrophoneEnabled = on;
    }),
    setCameraEnabled: vi.fn(),
    setScreenShareEnabled: vi.fn(),
  };
  constructor() {
    rooms.push(this);
  }
  on(event: string, fn: Handler) {
    this.handlers.set(event, [...(this.handlers.get(event) ?? []), fn]);
    return this;
  }
  emit(event: string, ...args: unknown[]) {
    for (const fn of this.handlers.get(event) ?? []) fn(...args);
  }
  async connect(url: string, token: string) {
    this.connected = { url, token };
  }
  async disconnect() {
    this.disconnected = true;
  }
  async startAudio() {}
}

vi.mock("livekit-client", () => ({
  Room: FakeRoom,
  RoomEvent: new Proxy({}, { get: (_t, k) => String(k) }),
  Track: { Source: { Camera: "camera", Microphone: "microphone", ScreenShare: "screen_share", ScreenShareAudio: "screen_share_audio" } },
  ConnectionQuality: { Excellent: "excellent", Good: "good", Poor: "poor", Lost: "lost", Unknown: "unknown" },
}));

vi.mock("@/components/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "teacher-1" } }),
}));

const { LiveRoomView } = await import("@/components/live/LiveRoom");

function json(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const school = { id: "s1", tenant_id: "t1", name: "دبستان نمونه", code: "main", timezone: "Asia/Tehran", status: "active", region_id: null, created_at: "" } as School;
const soon = new Date(Date.now() + 3_600_000).toISOString();
const later = new Date(Date.now() + 2 * 3_600_000).toISOString();

const session: LiveSession = {
  id: "ls1",
  school_id: "s1",
  teacher_assignment_id: "ta1",
  classroom_id: "r1",
  classroom_name: "۷/۱",
  subject_name: "علوم",
  teacher_user_id: "teacher-1",
  teacher_name: "معلم آزمایشی",
  title: "کلاس فتوسنتز",
  description: null,
  status: "scheduled",
  private_chat_enabled: true,
  students_can_share_files: false,
  guests_allowed: false,
  scheduled_start_at: soon,
  scheduled_end_at: later,
  started_at: null,
  ended_at: null,
  cancelled_at: null,
  cancel_reason: null,
  everyone_in_class: true,
  chat_enabled: true,
  students_can_unmute: true,
  students_can_video: true,
  recording_allowed: false,
  max_participants: 100,
  row_version: 1,
  participant_count: 3,
  connected_count: 0,
  can_moderate: true,
};

function stateOf(over: Partial<LiveSession> = {}, me: Partial<LiveState["me"]> = {}): LiveState {
  return {
    session: { ...session, ...over },
    me: { participant_id: "p-me", role: "student", can_moderate: false, can_draw: false, sources: ["microphone"], assigned_room_id: null, hand_raised: false, ...me },
    participants: [],
    rooms: [{ id: "room-main", kind: "main", name: "main", status: "open", participant_ids: [] }],
    messages: [],
    polls: [],
    hands: [],
    whiteboard_seq: 0,
    recording: false,
  };
}

const stroke = (seq: number, author = "p1"): WhiteboardOp => ({
  seq,
  kind: "stroke",
  data: { points: [[0.1, 0.1], [0.2, 0.2]], color: "#000000", width: 3, tool: "pen" },
  author_participant_id: author,
  created_at: "",
});

describe("live classroom rules on the client", () => {
  it("accepts only the server's nudges for this session", () => {
    const enc = (v: unknown) => new TextEncoder().encode(JSON.stringify(v));
    expect(parseSignal(enc({ t: "chat", s: "ls1", at: 1 }), "ls1")).toBe("chat");
    expect(parseSignal(enc({ t: "chat", s: "other", at: 1 }), "ls1")).toBeNull();
    expect(parseSignal(enc({ t: "run-this", s: "ls1" }), "ls1")).toBeNull();
    expect(parseSignal(new TextEncoder().encode("not json"), "ls1")).toBeNull();
  });

  it("folds whiteboard ops, merges reads and honours a reset", () => {
    const ops: WhiteboardOp[] = [stroke(1), stroke(2), { ...stroke(3), kind: "erase", data: { seq: 1 } }];
    expect(visibleStrokes(ops).map((s) => s.seq)).toEqual([2]);
    expect(visibleStrokes([...ops, { ...stroke(4), kind: "clear", data: {} }, stroke(5)]).map((s) => s.seq)).toEqual([5]);
    const held = [stroke(1), stroke(2)];
    expect(mergeBoard(held, { seq: 3, reset: false, ops: [stroke(2), stroke(3)] }).map((o) => o.seq)).toEqual([1, 2, 3]);
    expect(mergeBoard(held, { seq: 9, reset: true, ops: [stroke(9)] }).map((o) => o.seq)).toEqual([9]);
  });

  it("knows when to rejoin after a drop and backs off", () => {
    expect(rejoinPlan(1)).toBe("stop");
    expect(rejoinPlan(4)).toBe("removed");
    expect(rejoinPlan(2)).toBe("duplicate");
    expect(rejoinPlan(5)).toBe("refresh");
    expect(rejoinPlan(undefined)).toBe("retry");
    expect(rejoinPlan(9)).toBe("retry");
    expect([0, 1, 2, 10].map(rejoinDelay)).toEqual([1000, 2000, 4000, 30_000]);
  });

  it("moves to an open breakout room and back to the main room", () => {
    const s = stateOf();
    s.rooms.push({ id: "room-b1", kind: "breakout", name: "گروه ۱", status: "open", participant_ids: ["p-me"] });
    expect(targetRoomId({ ...s, me: { ...s.me, assigned_room_id: "room-b1" } })).toBe("room-b1");
    s.rooms[1] = { ...s.rooms[1]!, status: "closed" };
    expect(targetRoomId({ ...s, me: { ...s.me, assigned_room_id: "room-b1" } })).toBe("room-main");
  });

  it("splits students evenly and checks a draft", () => {
    expect(splitIntoRooms(["a", "b", "c", "d", "e"], 2)).toEqual([["a", "c", "e"], ["b", "d"]]);
    expect(splitIntoRooms(["a"], 0)).toEqual([["a"]]);
    const bad = validateLiveDraft({ assignment: "", title: " ", description: "", start: "", minutes: "1", chat: true, unmute: true, video: true, recording: false });
    expect(Object.keys(bad.errors).sort()).toEqual(["assignment", "minutes", "start", "title"]);
    expect(validateLiveDraft({ assignment: "ta1", title: "x", description: "", start: "2026-12-20T10:00", minutes: "45", chat: true, unmute: true, video: true, recording: false }).ok).toBe(true);
  });
});

describe("teacher live classes", () => {
  it("schedules a class for the teacher's own class with the chosen window", async () => {
    const created: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST" && path.endsWith("/schools/s1/live-sessions")) {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        created.push(body);
        return json(201, { ...session, id: "ls2", title: body.title });
      }
      if (path.endsWith("/schools/s1/live-sessions")) return json(200, created.length ? [session, { ...session, id: "ls2" }] : [session]);
      if (path.endsWith("/teacher-assignments"))
        return json(200, [
          { id: "ta1", teacher_user_id: "teacher-1", classroom_id: "r1", classroom_name: "۷/۱", subject_name: "علوم", teacher_name: "معلم آزمایشی" },
          { id: "ta2", teacher_user_id: "teacher-2", classroom_id: "r2", classroom_name: "۸/۱", subject_name: "ریاضی", teacher_name: "دیگری" },
        ]);
      if (path.endsWith("/participants")) return json(200, []);
      if (path.endsWith("/enrollments")) return json(200, []);
      throw new Error(`unexpected ${path}`);
    });
    const { container } = render(<LiveSection tenantId="t1" schools={[school]} canManage={false} />);
    expect(await screen.findByRole("button", { name: "کلاس فتوسنتز" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);

    // Only the teacher's own class is offered.
    const assignment = screen.getByLabelText("کلاس و درس") as HTMLSelectElement;
    expect(Array.from(assignment.options).map((o) => o.value)).toEqual(["", "ta1"]);

    fireEvent.click(screen.getByRole("button", { name: "برنامه‌ریزی" }));
    expect(await screen.findByText("عنوان را وارد کنید.")).toBeTruthy();

    fireEvent.change(assignment, { target: { value: "ta1" } });
    fireEvent.change(screen.getByLabelText("عنوان"), { target: { value: "مرور فصل ۲" } });
    // Jalali entry (D-111): 29 Azar 1405 is 20 December 2026.
    fireEvent.change(screen.getByLabelText("زمان شروع"), { target: { value: "۱۴۰۵/۰۹/۲۹" } });
    fireEvent.change(screen.getByLabelText("ساعت"), { target: { value: "۱۰:۰۰" } });
    fireEvent.change(screen.getByLabelText("مدت (دقیقه)"), { target: { value: "60" } });
    fireEvent.click(screen.getByLabelText("ضبط با رضایت شرکت‌کنندگان مجاز باشد"));
    fireEvent.click(screen.getByRole("button", { name: "برنامه‌ریزی" }));
    await waitFor(() => expect(created).toHaveLength(1));
    const body = created[0]!;
    expect(body).toMatchObject({ teacher_assignment_id: "ta1", title: "مرور فصل ۲", recording_allowed: true, chat_enabled: true });
    const span = new Date(String(body.scheduled_end_at)).getTime() - new Date(String(body.scheduled_start_at)).getTime();
    expect(span).toBe(60 * 60_000);
    expect(await screen.findByText("کلاس «مرور فصل ۲» برنامه‌ریزی شد.")).toBeTruthy();
  });

  it("follows a recording to its end without a refresh and explains a failed one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const rec = { id: "rec1", started_at: soon, ended_at: null, size_bytes: null, duration_seconds: null, retain_until: later, started_by_user_id: "teacher-1" };
    let status = "active";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (path.endsWith("/recording-readiness")) return json(200, { can_start: true, reasons: [], students_without_consent: 0 });
      if (path.endsWith("/recordings")) return json(200, [{ ...rec, status }]);
      if (path.endsWith("/live-sessions")) return json(200, [{ ...session, status: "live", recording_allowed: true }]);
      if (path.endsWith("/attendance")) return json(200, { session_id: "ls1", status: "live", started_at: soon, ended_at: null, class_seconds: 0, rows: [] });
      return json(200, []);
    });
    try {
      render(<LiveSection tenantId="t1" schools={[school]} canManage={false} />);
      fireEvent.click(await screen.findByRole("button", { name: "کلاس فتوسنتز" }));
      expect(await screen.findByRole("button", { name: "توقف ضبط" })).toBeTruthy();
      // Ending: a new recording cannot be started over the one being saved.
      status = "ending";
      await act(() => vi.advanceTimersByTimeAsync(5_100));
      expect(((await screen.findByRole("button", { name: "شروع ضبط" })) as HTMLButtonElement).disabled).toBe(true);
      status = "failed";
      await act(() => vi.advanceTimersByTimeAsync(5_100));
      expect(await screen.findByText(/آخرین ضبط ناموفق بود/)).toBeTruthy();
      expect((screen.getByRole("button", { name: "شروع ضبط" }) as HTMLButtonElement).disabled).toBe(false);
      // Settled: the page stops asking.
      const calls = vi.mocked(globalThis.fetch).mock.calls.length;
      await act(() => vi.advanceTimersByTimeAsync(20_000));
      expect(vi.mocked(globalThis.fetch).mock.calls.length).toBe(calls);
    } finally {
      vi.useRealTimers();
    }
  });

  it("lists a student's classes with the way in", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (path.endsWith("/my-live-sessions"))
        return json(200, [
          { id: "ls1", school_id: "s1", title: "کلاس فتوسنتز", classroom_name: "۷/۱", subject_name: "علوم", teacher_name: "معلم", status: "live", scheduled_start_at: soon, scheduled_end_at: later, started_at: soon, role: "student", can_join: true },
        ]);
      throw new Error(`unexpected ${path}`);
    });
    render(<MyLiveSection tenantId="t1" />);
    const link = await screen.findByRole("link", { name: "ورود به کلاس" });
    expect(link.getAttribute("href")).toBe("/t/t1/live/ls1");
  });
});

describe("live room", () => {
  beforeEach(() => {
    rooms.length = 0;
  });

  function api(states: LiveState[], log: { path: string; method: string; body?: unknown }[]) {
    let n = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      const method = init?.method ?? "GET";
      log.push({ path, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (path.endsWith("/state")) return json(200, states[Math.min(n++, states.length - 1)]);
      if (path.endsWith("/whiteboard")) return json(method === "POST" ? 201 : 200, { seq: 0, ops: [], reset: true });
      if (path.endsWith("/join"))
        return json(200, { url: "wss://media.example", token: "tok-1", expires_at: later, room_name: "r", room_id: "room-main", room_kind: "main", identity: "p-me", role: "student", sources: ["microphone"] });
      if (path.endsWith("/messages") && method === "POST") return json(201, { id: "m1" });
      if (path.endsWith("/quality")) return json(204, undefined);
      throw new Error(`unexpected ${method} ${path}`);
    });
  }

  it("waits for the teacher, then joins with the API's token and acts on server nudges only", async () => {
    const log: { path: string; method: string; body?: unknown }[] = [];
    api([stateOf({ status: "live", started_at: soon })], log);
    render(<LiveRoomView tenantId="t1" sessionId="ls1" />);
    fireEvent.click(await screen.findByRole("button", { name: "ورود به کلاس" }));
    await waitFor(() => expect(rooms[0]?.connected).toEqual({ url: "wss://media.example", token: "tok-1" }));
    expect(await screen.findByText("به کلاس وصل هستید")).toBeTruthy();
    // The student was offered the microphone only.
    expect((screen.getByRole("button", { name: "روشن کردن دوربین" }) as HTMLButtonElement).disabled).toBe(true);

    const reads = () => log.filter((l) => l.path.endsWith("/state")).length;
    const before = reads();
    const nudge = new TextEncoder().encode(JSON.stringify({ t: "chat", s: "ls1", at: 1 }));
    // A peer's data on the same topic is ignored; only the server's (no participant) counts.
    act(() => rooms[0]!.emit("DataReceived", nudge, { identity: "p-other" }, 0, "school.v1"));
    act(() => rooms[0]!.emit("DataReceived", nudge, undefined, 0, "other-topic"));
    await new Promise((r) => setTimeout(r, 400));
    expect(reads()).toBe(before);
    act(() => rooms[0]!.emit("DataReceived", nudge, undefined, 0, "school.v1"));
    await waitFor(() => expect(reads()).toBe(before + 1));

    // Connection quality is reported once per change.
    act(() => rooms[0]!.emit("ConnectionQualityChanged", "poor", { isLocal: true }));
    act(() => rooms[0]!.emit("ConnectionQualityChanged", "poor", { isLocal: true }));
    await waitFor(() => expect(log.filter((l) => l.path.endsWith("/quality"))).toHaveLength(1));
    expect(log.find((l) => l.path.endsWith("/quality"))?.body).toEqual({ quality: "poor" });

    // Chat goes to the API with an idempotency key, never over LiveKit.
    fireEvent.change(screen.getByLabelText("متن پیام"), { target: { value: "سلام" } });
    fireEvent.click(screen.getByRole("button", { name: "ارسال" }));
    await waitFor(() => expect(log.some((l) => l.method === "POST" && l.path.endsWith("/messages"))).toBe(true));
    const sent = log.find((l) => l.method === "POST" && l.path.endsWith("/messages"))!.body as Record<string, string>;
    expect(sent.kind).toBe("chat");
    expect(sent.body).toBe("سلام");
    expect(sent.client_msg_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);

    // Removed by the teacher: say so and do not rejoin.
    act(() => rooms[0]!.emit("Disconnected", 4));
    expect(await screen.findByText("معلم شما را از این کلاس خارج کرده است.")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 1200));
    expect(rooms).toHaveLength(1);
  });

  it("shows a waiting student no join button and a teacher the start button", async () => {
    const log: { path: string; method: string }[] = [];
    api([stateOf()], log);
    const { unmount } = render(<LiveRoomView tenantId="t1" sessionId="ls1" />);
    expect(await screen.findByText("منتظر معلم")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "ورود به کلاس" })).toBeNull();
    unmount();
    api([stateOf({}, { role: "host", can_moderate: true })], log);
    render(<LiveRoomView tenantId="t1" sessionId="ls1" />);
    expect(await screen.findByRole("button", { name: "شروع کلاس و ورود" })).toBeTruthy();
  });

  it("rejoins by itself after a network drop LiveKit could not recover", async () => {
    const log: { path: string; method: string }[] = [];
    api([stateOf({ status: "live", started_at: soon })], log);
    render(<LiveRoomView tenantId="t1" sessionId="ls1" />);
    fireEvent.click(await screen.findByRole("button", { name: "ورود به کلاس" }));
    await waitFor(() => expect(rooms[0]?.connected).toBeTruthy());
    act(() => rooms[0]!.emit("Disconnected", 0));
    expect(await screen.findByText("اتصال قطع شد؛ در حال اتصال دوباره…")).toBeTruthy();
    await waitFor(() => expect(rooms[1]?.connected).toBeTruthy(), { timeout: 3000 });
    expect(log.filter((l) => l.path.endsWith("/join"))).toHaveLength(2);
  });
});

describe("video tiles", () => {
  it("shows the picture again after a camera is turned off and on", async () => {
    const { Stage } = await import("@/components/live/LiveRoom");
    const attached = new Set<Element>();
    const track = { attach: (el: Element) => void attached.add(el), detach: (el: Element) => void attached.delete(el) };
    const camera = { track, isMuted: false };
    const person = (identity: string, isLocal: boolean, pub?: typeof camera) => ({
      identity,
      isLocal,
      isSpeaking: false,
      getTrackPublication: (source: string) => (source === "camera" ? pub : undefined),
    });
    const room = {
      localParticipant: person("p-me", true),
      remoteParticipants: new Map([["p-student", person("p-student", false, camera)]]),
    } as unknown as Parameters<typeof Stage>[0]["room"];
    const names = new Map([["p-student", { display_name: "Student" }]]);
    const { container, rerender } = render(<Stage room={room} names={names} />);
    const shown = () => container.querySelector("video");
    expect(attached.has(shown()!)).toBe(true);

    camera.isMuted = true;
    rerender(<Stage room={room} names={names} />);
    expect(shown()).toBeNull();
    expect(attached.size).toBe(0);

    camera.isMuted = false;
    rerender(<Stage room={room} names={names} />);
    expect(shown()).not.toBeNull();
    expect(attached.has(shown()!)).toBe(true);
  });
});
