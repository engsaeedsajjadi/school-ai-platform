import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ClassSettingsPanel, FilesPanel, GuestBanner, GuestsPanel, PrivateChatPanel } from "@/components/live/LiveExtras";
import { guestLink, type LiveFile, type LiveGuest, type LiveMessage, type LiveParticipant, type LiveSession } from "@/lib/live";

// REM-008: private messages, files and guests. The livekit stand-in records connects only.
const rooms: { connected: { url: string; token: string } | null; disconnected: boolean }[] = [];
class FakeRoom {
  connected: { url: string; token: string } | null = null;
  disconnected = false;
  remoteParticipants = new Map();
  localParticipant = {
    identity: "guest-g1",
    isLocal: true,
    isMicrophoneEnabled: false,
    isCameraEnabled: false,
    getTrackPublication: () => undefined,
    setMicrophoneEnabled: vi.fn(),
    setCameraEnabled: vi.fn(),
  };
  constructor() {
    rooms.push(this);
  }
  on() {
    return this;
  }
  async connect(url: string, token: string) {
    this.connected = { url, token };
  }
  async disconnect() {
    this.disconnected = true;
  }
}
vi.mock("livekit-client", () => ({
  Room: FakeRoom,
  RoomEvent: new Proxy({}, { get: (_t, k) => String(k) }),
  Track: { Source: { Camera: "camera", Microphone: "microphone", ScreenShare: "screen_share", ScreenShareAudio: "screen_share_audio" } },
  ConnectionQuality: { Excellent: "excellent", Good: "good", Poor: "poor", Lost: "lost", Unknown: "unknown" },
}));
vi.mock("@/components/AuthProvider", () => ({ useAuth: () => ({ user: null }) }));

const { GuestRoom, GUEST_STORE } = await import("@/components/live/GuestRoom");

function json(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const now = new Date().toISOString();
const person = (id: string, role: LiveParticipant["role"], name: string): LiveParticipant => ({
  id, user_id: `u-${id}`, display_name: name, role, status: "allowed", can_unmute: true, can_video: true, can_share_screen: false, can_draw: false,
  connected: true, assigned_room_id: null, current_room_id: null, first_joined_at: null, last_left_at: null, attended_seconds: 0, join_count: 1,
}) as LiveParticipant;
const teacher = person("p-t", "host", "معلم");
const student = person("p-s", "student", "سارا");
const other = person("p-o", "student", "علی");

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("private messages panel", () => {
  it("lets a student write to staff only and warns that staff can read it", async () => {
    const onSend = vi.fn(async () => true);
    const { container } = render(
      <PrivateChatPanel messages={[]} participants={[teacher, student, other]} myId="p-s" canModerate={false} enabled onSend={onSend} onReport={vi.fn()} />,
    );
    expect(screen.getByRole("note").textContent).toContain("مسئول حفاظت");
    const options = Array.from((screen.getByLabelText("به") as HTMLSelectElement).options).map((o) => o.value);
    expect(options).toEqual(["p-t"]);
    fireEvent.change(screen.getByLabelText("نوشتن پیام خصوصی"), { target: { value: "سؤال دارم" } });
    fireEvent.click(screen.getByRole("button", { name: "فرستادن پیام خصوصی" }));
    await waitFor(() => expect(onSend).toHaveBeenCalledWith("p-t", "سؤال دارم"));
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("shows the closed notice when the teacher turned it off, and offers a report on received messages", () => {
    const onReport = vi.fn();
    const msg: LiveMessage = { id: "m1", kind: "private", body: "سلام", hidden: false, sender_participant_id: "p-t", sender_name: "معلم", sender_role: "host", created_at: now, answered_at: null, recipient_participant_id: "p-s", recipient_name: "سارا" };
    render(<PrivateChatPanel messages={[msg]} participants={[teacher, student]} myId="p-s" canModerate={false} enabled={false} onSend={vi.fn()} onReport={onReport} />);
    expect(screen.getByText("معلم پیام خصوصی را بسته است.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "گزارش این پیام" }));
    expect(onReport).toHaveBeenCalledWith(msg);
  });
});

describe("files, settings and guests panels", () => {
  it("hides the upload control when sharing is closed", () => {
    const f: LiveFile = { id: "f1", file_name: "درس.pdf", mime_type: "application/pdf", size_bytes: 1000, uploader_participant_id: "p-t", uploader_name: "معلم", uploader_role: "host", created_at: now, can_delete: false };
    const onOpen = vi.fn();
    render(<FilesPanel files={[f]} canUpload={false} onUpload={vi.fn()} onOpen={onOpen} onDelete={vi.fn()} />);
    expect(document.querySelector("input[type=file]")).toBeNull();
    expect(screen.queryByRole("button", { name: "حذف" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /درس\.pdf/ }));
    expect(onOpen).toHaveBeenCalledWith(f);
  });

  it("toggles one class setting at a time", () => {
    const onChange = vi.fn();
    const s = { chat_enabled: true, private_chat_enabled: true, students_can_share_files: false, guests_allowed: false } as LiveSession;
    render(<ClassSettingsPanel session={s} onChange={onChange} />);
    fireEvent.click(screen.getByLabelText("ورود مهمان با لینک دعوت و تأیید معلم"));
    expect(onChange).toHaveBeenCalledWith({ guests_allowed: true });
  });

  it("admits a waiting guest with the chosen media and shows the banner once admitted", () => {
    const g: LiveGuest = { id: "g1", display_name: "بازرس", status: "waiting", invite_label: "اداره", connected: false, can_unmute: false, can_video: false, created_at: now, decided_at: null };
    const onDecide = vi.fn();
    render(<GuestsPanel guests={[g]} invites={[]} origin="https://school.example" onInvite={vi.fn(async () => null)} onRevoke={vi.fn()} onDecide={onDecide} />);
    fireEvent.click(screen.getByLabelText("اجازه دوربین برای مهمان"));
    fireEvent.click(screen.getByRole("button", { name: "پذیرش" }));
    expect(onDecide).toHaveBeenCalledWith(g, "admit", { can_unmute: true, can_video: false });
    cleanup();
    render(<GuestBanner guests={[{ ...g, status: "admitted" }]} />);
    expect(screen.getByText(/مهمان در کلاس حضور دارد/).textContent).toContain("بازرس");
  });

  it("puts the invite secret in the fragment, never the query", () => {
    expect(guestLink("https://school.example", "abc.def")).toBe("https://school.example/live-guest#abc.def");
  });
});

describe("guest page", () => {
  beforeEach(() => {
    rooms.length = 0;
  });

  it("asks to join, waits, then connects with audio and video only once admitted", async () => {
    const log: { path: string; method: string; headers: Headers }[] = [];
    const me = { guest_id: "g1", session_title: "کلاس علوم", display_name: "بازرس" };
    let admitted = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = new URL(String(input), "http://localhost").pathname;
      log.push({ path, method: init?.method ?? "GET", headers: new Headers(init?.headers) });
      if (path.endsWith("/live-guest/requests")) return json(201, { ...me, status: "waiting", session_status: "live", guest_token: "gt-secret" });
      if (path.endsWith("/live-guest/me")) return json(200, { ...me, status: admitted ? "admitted" : "waiting", session_status: "live" });
      if (path.endsWith("/live-guest/join")) return json(200, { url: "wss://media.example", token: "lk-1", expires_at: now, identity: "guest-g1", sources: ["microphone", "camera"] });
      throw new Error(`unexpected ${path}`);
    });
    render(<GuestRoom inviteToken="tenant.invite-secret-value" />);
    fireEvent.change(screen.getByLabelText("نام نمایشی"), { target: { value: "بازرس" } });
    fireEvent.click(screen.getByRole("button", { name: "درخواست ورود" }));
    expect(await screen.findByText(/منتظر تأیید معلم/)).toBeTruthy();
    expect(JSON.parse(sessionStorage.getItem(GUEST_STORE) ?? "{}").token).toBe("gt-secret");
    expect(rooms).toHaveLength(0);

    admitted = true;
    cleanup();
    render(<GuestRoom inviteToken={null} />);
    await waitFor(() => expect(rooms[0]?.connected).toEqual({ url: "wss://media.example", token: "lk-1" }));
    expect(await screen.findByRole("button", { name: "روشن کردن میکروفون" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "روشن کردن دوربین" })).toBeTruthy();
    // No chat, files or roster for a guest.
    expect(screen.queryByText("پیام خصوصی")).toBeNull();
    expect(screen.queryByText(/فایل/)).toBeNull();
    const join = log.find((l) => l.path.endsWith("/join"));
    expect(join?.headers.get("X-Live-Guest-Token")).toBe("gt-secret");
    expect(join?.headers.get("Authorization")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "خروج" }));
    expect(rooms[0]?.disconnected).toBe(true);
    expect(sessionStorage.getItem(GUEST_STORE)).toBeNull();
  });

  it("says a bad link is not valid without saying why", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(404, { error: { code: "not_found", message: "invite not found" } }));
    render(<GuestRoom inviteToken="tenant.bad-link-value-xxxxxxxx" />);
    fireEvent.change(screen.getByLabelText("نام نمایشی"), { target: { value: "کسی" } });
    fireEvent.click(screen.getByRole("button", { name: "درخواست ورود" }));
    expect(await screen.findByText("این پیوند دعوت معتبر نیست یا منقضی شده است.")).toBeTruthy();
  });
});
