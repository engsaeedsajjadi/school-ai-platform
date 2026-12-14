"use client";

import Link from "next/link";
import { LogOut, Mic, MicOff, MonitorUp, PhoneOff, ShieldCheck, Video, VideoOff } from "lucide-react";
import {
  ConnectionQuality,
  Room,
  RoomEvent,
  Track,
  type Participant,
  type RemoteParticipant,
} from "livekit-client";
import { useCallback, useEffect, useReducer, useRef, useState } from "react";

import { Alert, Badge, Button } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  live,
  MAX_REJOIN_ATTEMPTS,
  mergeBoard,
  parseSignal,
  rejoinDelay,
  rejoinPlan,
  SIGNAL_TOPIC,
  targetRoomId,
  type LiveParticipant,
  type LiveQuality,
  type GuestInvite,
  type LiveMessage,
  type LiveSource,
  type LiveState,
  type RecordingConsent,
  type SignalKind,
  type WhiteboardOp,
} from "@/lib/live";
import { liveStatusLabels, messageFor } from "@/lib/messages";
import { safeguarding } from "@/lib/safeguarding";

import { errorText, type Notice } from "../tenant/shared";
import { ClassSettingsPanel, FilesPanel, GuestBanner, GuestsPanel, PrivateChatPanel, ReportMessageForm } from "./LiveExtras";
import { BreakoutsPanel, ChatPanel, HandsPanel, Panel, ParticipantsPanel, PollsPanel, WhiteboardPanel } from "./LivePanels";

export type Conn = "idle" | "connecting" | "connected" | "reconnecting";

/** Codes after which joining again cannot help until something changes. */
const FINAL_JOIN_CODES = new Set(["live_removed", "live_session_closed", "live_not_started", "live_too_early", "not_found", "forbidden"]);
const SAFETY_REFRESH_MS = 20_000;

const QUALITY: Partial<Record<ConnectionQuality, LiveQuality>> = {
  [ConnectionQuality.Excellent]: "excellent",
  [ConnectionQuality.Good]: "good",
  [ConnectionQuality.Poor]: "poor",
  [ConnectionQuality.Lost]: "lost",
};

/**
 * The class itself. The Core API is asked for everything (state, a short-lived join token,
 * chat, polls, the board); LiveKit only carries audio, video and screen share, plus tiny
 * "re-read X" nudges from the API that this page re-checks against the API.
 */
export function LiveRoomView({ tenantId, sessionId }: { tenantId: string; sessionId: string }) {
  const [state, setState] = useState<LiveState | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [ops, setOps] = useState<WhiteboardOp[]>([]);
  const [conn, setConn] = useState<Conn>("idle");
  const [notice, setNotice] = useState<Notice>(null);
  const [sources, setSources] = useState<LiveSource[]>([]);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [consent, setConsent] = useState<RecordingConsent | null>(null);
  const [invites, setInvites] = useState<GuestInvite[]>([]);
  const [reporting, setReporting] = useState<LiveMessage | null>(null);
  // The connected media room, for rendering; roomRef is the same object for callbacks.
  const [room, setRoom] = useState<Room | null>(null);
  const [, bump] = useReducer((x: number) => x + 1, 0);

  const roomRef = useRef<Room | null>(null);
  const joinedRoom = useRef<string | null>(null);
  const boardSeq = useRef(0);
  const attempts = useRef(0);
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stateTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastQuality = useRef<LiveQuality | null>(null);
  const alive = useRef(true);
  const connectRef = useRef<() => Promise<void>>(async () => {});

  const loadState = useCallback(
    (): Promise<LiveState | null> =>
      live.state(tenantId, sessionId).then(
        (s) => {
          if (!alive.current) return null;
          setState(s);
          setLoadError(null);
          const media = roomRef.current;
          if (media && (s.session.status === "ended" || s.session.status === "cancelled")) {
            // The class is over: leave the media room (LiveKit closes it too).
            roomRef.current = null;
            joinedRoom.current = null;
            setRoom(null);
            setConn("idle");
            void media.disconnect();
          }
          return s;
        },
        (err: unknown) => {
          if (alive.current) setLoadError(errorText(err));
          return null;
        },
      ),
    [tenantId, sessionId],
  );

  const loadBoard = useCallback(
    (): Promise<void> =>
      live.whiteboard(tenantId, sessionId, boardSeq.current || undefined).then(
        (b) => {
          if (!alive.current) return;
          boardSeq.current = b.seq;
          setOps((held) => mergeBoard(held, b));
        },
        // The next nudge or the safety refresh reads it again.
        () => undefined,
      ),
    [tenantId, sessionId],
  );

  /** Coalesce bursts of nudges into one state read. */
  const scheduleState = useCallback(() => {
    if (stateTimer.current) return;
    stateTimer.current = setTimeout(() => {
      stateTimer.current = null;
      void loadState();
    }, 250);
  }, [loadState]);

  const onSignal = useCallback(
    (kind: SignalKind) => {
      if (kind === "whiteboard") void loadBoard();
      else scheduleState();
    },
    [loadBoard, scheduleState],
  );

  const leave = useCallback(async () => {
    if (retryTimer.current) clearTimeout(retryTimer.current);
    retryTimer.current = null;
    const room = roomRef.current;
    roomRef.current = null;
    joinedRoom.current = null;
    setRoom(null);
    setConn("idle");
    if (room) await room.disconnect();
  }, []);

  const connect = useCallback(async () => {
    if (retryTimer.current) clearTimeout(retryTimer.current);
    retryTimer.current = null;
    const previous = roomRef.current;
    roomRef.current = null;
    if (previous) await previous.disconnect();
    setConn("connecting");
    let info;
    try {
      info = await live.join(tenantId, sessionId);
    } catch (err) {
      if (!alive.current) return;
      if (err instanceof ApiError && FINAL_JOIN_CODES.has(err.code)) {
        setConn("idle");
        setNotice({ tone: "danger", text: messageFor(err.code) });
        void loadState();
        return;
      }
      retryLater();
      return;
    }
    const room = new Room({ adaptiveStream: true, dynacast: true });
    const mine = () => roomRef.current === room;
    room
      .on(RoomEvent.Reconnecting, () => mine() && setConn("reconnecting"))
      .on(RoomEvent.Reconnected, () => {
        if (!mine()) return;
        setConn("connected");
        void loadState();
        void loadBoard();
      })
      .on(RoomEvent.Disconnected, (reason) => {
        if (!mine()) return; // replaced on purpose (breakout move, rejoin)
        roomRef.current = null;
        joinedRoom.current = null;
        setRoom(null);
        setConn("idle");
        const plan = rejoinPlan(reason);
        if (plan === "removed") setNotice({ tone: "danger", text: messageFor("live_removed") });
        else if (plan === "duplicate")
          setNotice({ tone: "danger", text: tr("این کلاس در پنجره یا دستگاه دیگری باز شد.", "This class was opened in another window or device.") });
        else if (plan === "refresh")
          void loadState().then((s) => {
            if (s?.session.status === "live") void connectRef.current();
          });
        else if (plan === "retry") retryLater();
      })
      .on(RoomEvent.DataReceived, (payload, participant, _kind, topic) => {
        // Only the server's own messages (no participant) on our topic count.
        if (participant !== undefined || topic !== SIGNAL_TOPIC) return;
        const kind = parseSignal(payload, sessionId);
        if (kind) onSignal(kind);
      })
      .on(RoomEvent.ConnectionQualityChanged, (q, p) => {
        if (!p.isLocal) return bump();
        const quality = QUALITY[q];
        if (!quality || quality === lastQuality.current) return;
        lastQuality.current = quality;
        void live.quality(tenantId, sessionId, quality).catch(() => undefined);
      })
      .on(RoomEvent.AudioPlaybackStatusChanged, () => setAudioBlocked(!room.canPlaybackAudio))
      .on(RoomEvent.TrackSubscribed, bump)
      .on(RoomEvent.TrackUnsubscribed, bump)
      .on(RoomEvent.TrackMuted, bump)
      .on(RoomEvent.TrackUnmuted, bump)
      .on(RoomEvent.LocalTrackPublished, bump)
      .on(RoomEvent.LocalTrackUnpublished, bump)
      .on(RoomEvent.ParticipantConnected, bump)
      .on(RoomEvent.ParticipantDisconnected, bump)
      .on(RoomEvent.ActiveSpeakersChanged, bump);
    roomRef.current = room;
    try {
      await room.connect(info.url, info.token);
    } catch {
      if (mine()) {
        roomRef.current = null;
        retryLater();
      }
      return;
    }
    if (!mine() || !alive.current) {
      await room.disconnect();
      return;
    }
    attempts.current = 0;
    joinedRoom.current = info.room_id;
    setRoom(room);
    setSources(info.sources);
    setConn("connected");
    setNotice(null);
    await room.startAudio().catch(() => undefined);
    setAudioBlocked(!room.canPlaybackAudio);
    void loadState();
    void loadBoard();

    function retryLater() {
      if (!alive.current) return;
      if (attempts.current >= MAX_REJOIN_ATTEMPTS) {
        setConn("idle");
        setNotice({ tone: "danger", text: tr("اتصال به کلاس برقرار نشد. اتصال اینترنت را بررسی کنید و دوباره وارد شوید.", "Could not connect to the class. Check your connection and join again.") });
        return;
      }
      setConn("reconnecting");
      const wait = rejoinDelay(attempts.current);
      attempts.current += 1;
      retryTimer.current = setTimeout(() => void connectRef.current(), wait);
    }
  }, [tenantId, sessionId, loadState, loadBoard, onSignal]);

  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  // First read, a slow safety refresh (a lost nudge is caught here), and cleanup.
  useEffect(() => {
    alive.current = true;
    void loadState();
    void loadBoard();
    const timer = setInterval(() => void loadState(), SAFETY_REFRESH_MS);
    return () => {
      alive.current = false;
      clearInterval(timer);
      if (retryTimer.current) clearTimeout(retryTimer.current);
      if (stateTimer.current) clearTimeout(stateTimer.current);
      const room = roomRef.current;
      roomRef.current = null;
      void room?.disconnect();
    };
  }, [loadState, loadBoard]);

  // Breakout rooms open or close: move to the room the API now assigns.
  useEffect(() => {
    if (!state || conn !== "connected") return;
    if (state.session.status !== "live") return;
    const target = targetRoomId(state);
    if (target && joinedRoom.current && target !== joinedRoom.current) void connect();
  }, [state, conn, connect]);

  const recordingAllowed = state?.session.recording_allowed ?? false;
  useEffect(() => {
    if (!recordingAllowed) return;
    live.consent(tenantId, sessionId).then(
      (c) => alive.current && setConsent(c),
      () => undefined,
    );
  }, [tenantId, sessionId, recordingAllowed]);

  async function act<T>(fn: () => Promise<T>, after?: () => Promise<unknown>): Promise<boolean> {
    try {
      await fn();
      await (after ?? loadState)();
      return true;
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
      return false;
    }
  }

  async function toggle(source: LiveSource) {
    const lp = roomRef.current?.localParticipant;
    if (!lp) return;
    try {
      if (source === "microphone") await lp.setMicrophoneEnabled(!lp.isMicrophoneEnabled);
      else if (source === "camera") await lp.setCameraEnabled(!lp.isCameraEnabled);
      else await lp.setScreenShareEnabled(!lp.isScreenShareEnabled);
    } catch (err) {
      setNotice({ tone: "danger", text: mediaError(err) });
    }
    bump();
  }

  if (!state) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-6">
        {loadError ? <Alert>{loadError}</Alert> : <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>}
      </main>
    );
  }

  const s = state.session;
  const me = state.me;
  const guests = state.guests ?? [];
  const mod = me.can_moderate;
  const lp = room?.localParticipant;
  // Tiles are labelled from the roster; guests (identity "guest-<id>") by the name they gave.
  const names = new Map<string, { display_name: string }>([
    ...state.participants.map((p): [string, { display_name: string }] => [p.id, p]),
    ...guests.map((g): [string, { display_name: string }] => [`guest-${g.id}`, { display_name: `${g.display_name} · ${tr("مهمان", "guest")}` }]),
  ]);
  const patchSession = (patch: Parameters<typeof live.update>[3] extends infer P ? Omit<P & object, "row_version"> : never) =>
    void act(() => live.update(tenantId, sid, sessionId, { row_version: s.row_version, ...patch }));
  const loadInvites = () => live.guestInvites(tenantId, sessionId).then(setInvites, () => undefined);
  const closed = s.status === "ended" || s.status === "cancelled";
  const sid = s.school_id;

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-4">
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-lg)] border border-border bg-surface p-4 shadow-[var(--shadow-card)]">
        <div className="flex min-w-0 items-start gap-3">
          <span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-[var(--radius-md)] bg-primary-soft text-primary [&_svg]:size-5">
            <Video />
          </span>
          <div className="min-w-0">
            <h1 className="text-h3 font-extrabold">{s.title}</h1>
            <p className="text-sm text-text-muted">
              {`${s.classroom_name} · ${s.subject_name} · ${s.teacher_name} · ${formatJalaliDateTime(s.scheduled_start_at)}`}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2" aria-live="polite">
          <Badge tone={s.status === "live" ? "success" : s.status === "cancelled" ? "danger" : "neutral"}>{liveStatusLabels[s.status]}</Badge>
          <ConnBadge conn={conn} />
          {state.recording ? (
            <Badge tone="danger">{tr("● در حال ضبط", "● Recording")}</Badge>
          ) : null}
        </div>
      </header>

      {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      <GuestBanner guests={guests} />
      {audioBlocked && conn === "connected" ? (
        <Alert tone="success">
          <span className="me-2">{tr("مرورگر پخش صدا را متوقف کرده است.", "The browser paused the sound.")}</span>
          <button type="button" className="underline" onClick={() => void room?.startAudio().then(() => setAudioBlocked(false))}>
            {tr("فعال کردن صدا", "Turn the sound on")}
          </button>
        </Alert>
      ) : null}

      {recordingAllowed && consent && !closed ? (
        <ConsentBar
          consent={consent}
          onDecide={(d) =>
            void act(
              async () => setConsent(await live.setConsent(tenantId, sessionId, d, consent.policy_version)),
              async () => undefined,
            )
          }
        />
      ) : null}

      {closed ? (
        <Alert tone="success">
          {s.status === "ended" ? tr("این کلاس به پایان رسید.", "This class has ended.") : tr("این کلاس لغو شد.", "This class was cancelled.")}{" "}
          <Link href={`/t/${encodeURIComponent(tenantId)}`} className="underline">
            {tr("بازگشت", "Back")}
          </Link>
        </Alert>
      ) : conn === "idle" ? (
        <Lobby
          state={state}
          onStart={() => void act(() => live.start(tenantId, sid, sessionId)).then((ok) => ok && void connect())}
          onJoin={() => void connect()}
        />
      ) : (
        <div
          className="sticky top-[calc(var(--header-height)+0.5rem)] z-10 flex flex-wrap items-center gap-2 rounded-[var(--radius-lg)] border border-border bg-surface-elevated/95 p-2 shadow-[var(--shadow-card)] backdrop-blur"
          role="toolbar"
          aria-label={tr("کنترل‌های کلاس", "Class controls")}
        >
          <MediaButton on={!!lp?.isMicrophoneEnabled} allowed={sources.includes("microphone")} onClick={() => void toggle("microphone")} icons={[<MicOff key="off" />, <Mic key="on" />]} label={[tr("روشن کردن میکروفون", "Turn mic on"), tr("خاموش کردن میکروفون", "Turn mic off")]} />
          <MediaButton on={!!lp?.isCameraEnabled} allowed={sources.includes("camera")} onClick={() => void toggle("camera")} icons={[<VideoOff key="off" />, <Video key="on" />]} label={[tr("روشن کردن دوربین", "Turn camera on"), tr("خاموش کردن دوربین", "Turn camera off")]} />
          <MediaButton on={!!lp?.isScreenShareEnabled} allowed={sources.includes("screen_share")} onClick={() => void toggle("screen_share")} icons={[<MonitorUp key="off" />, <MonitorUp key="on" />]} label={[tr("اشتراک صفحه", "Share screen"), tr("توقف اشتراک صفحه", "Stop sharing")]} />
          <span className="ms-auto flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => void leave()}>
              <LogOut aria-hidden="true" className="size-4" />
              {tr("خروج از کلاس", "Leave the class")}
            </Button>
            {mod && s.status === "live" ? (
              <Button variant="danger" onClick={() => void act(() => live.end(tenantId, sid, sessionId))}>
                <PhoneOff aria-hidden="true" className="size-4" />
                {tr("پایان کلاس برای همه", "End the class for everyone")}
              </Button>
            ) : null}
          </span>
        </div>
      )}

      {!closed && room && conn !== "idle" ? <Stage room={room} names={names} /> : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-4 lg:col-span-2">
          <WhiteboardPanel
            ops={ops}
            myId={me.participant_id}
            canDraw={!closed && s.status === "live" && (mod || me.can_draw)}
            canClear={mod}
            onStroke={(stroke) =>
              void act(
                async () => {
                  const b = await live.draw(tenantId, sessionId, { kind: "stroke", data: stroke, after_seq: boardSeq.current });
                  boardSeq.current = b.seq;
                  setOps((held) => mergeBoard(held, b));
                },
                async () => undefined,
              )
            }
            onErase={(seq) => void act(() => live.draw(tenantId, sessionId, { kind: "erase", data: { seq } }), loadBoard)}
            onClear={() => void act(() => live.draw(tenantId, sessionId, { kind: "clear" }), loadBoard)}
          />
          {mod && !closed ? (
            <ParticipantsPanel
              participants={state.participants}
              myId={me.participant_id}
              onMute={(p: LiveParticipant) => void act(() => live.mute(tenantId, sid, sessionId, p.id))}
              onRemove={(p: LiveParticipant) => void act(() => live.remove(tenantId, sid, sessionId, p.id))}
            />
          ) : null}
          {mod && s.status === "live" ? (
            <BreakoutsPanel
              rooms={state.rooms}
              participants={state.participants}
              onOpen={(rooms) => void act(() => live.openBreakouts(tenantId, sessionId, rooms))}
              onClose={() => void act(() => live.closeBreakouts(tenantId, sessionId))}
            />
          ) : null}
        </div>
        <div className="flex flex-col gap-4">
          {!closed ? (
            <HandsPanel
              hands={state.hands}
              myId={me.participant_id}
              canModerate={mod}
              onRaise={() => void act(() => live.raiseHand(tenantId, sessionId))}
              onLower={(pid) => void act(() => live.lowerHand(tenantId, sessionId, pid))}
            />
          ) : null}
          {reporting ? (
            <ReportMessageForm
              message={reporting}
              onCancel={() => setReporting(null)}
              onSubmit={(description) =>
                act(
                  () =>
                    safeguarding.file(tenantId, {
                      school_id: sid,
                      category: "harassment",
                      context: "live_class",
                      context_ref: reporting.id,
                      subject_user_id: state.participants.find((p) => p.id === reporting.sender_participant_id)?.user_id ?? null,
                      description,
                    }),
                  async () => setNotice({ tone: "success", text: tr("گزارش شما به مسئول حفاظت مدرسه رسید.", "Your report reached the school's safeguarding lead.") }),
                )
              }
            />
          ) : null}
          {!closed && s.status === "live" ? (
            <PrivateChatPanel
              messages={state.messages}
              participants={state.participants}
              myId={me.participant_id}
              canModerate={mod}
              enabled={s.private_chat_enabled}
              onSend={(to, body) => act(() => live.sendPrivate(tenantId, sessionId, to, body))}
              onReport={setReporting}
            />
          ) : null}
          <FilesPanel
            files={state.files ?? []}
            canUpload={!closed && (mod || (s.status === "live" && s.students_can_share_files))}
            onUpload={(file) => act(() => live.uploadFile(tenantId, sessionId, file))}
            onOpen={(f) =>
              void act(
                async () => {
                  const { url } = await live.fileLink(tenantId, sessionId, f.id);
                  window.open(url, "_blank", "noopener");
                },
                async () => undefined,
              )
            }
            onDelete={(f) => void act(() => live.deleteFile(tenantId, sessionId, f.id))}
          />
          {mod && !closed ? <ClassSettingsPanel session={s} onChange={patchSession} /> : null}
          {mod && !closed && s.guests_allowed ? (
            <GuestsPanel
              guests={guests}
              invites={invites}
              origin={typeof window === "undefined" ? "" : window.location.origin}
              onInvite={async (input) => {
                try {
                  const made = await live.createGuestInvite(tenantId, sessionId, input);
                  await loadInvites();
                  return made.token;
                } catch (err) {
                  setNotice({ tone: "danger", text: errorText(err) });
                  return null;
                }
              }}
              onRevoke={(id) => void act(() => live.revokeGuestInvite(tenantId, sessionId, id), loadInvites)}
              onDecide={(g, decision, media) => void act(() => live.decideGuest(tenantId, sessionId, g.id, decision, media))}
            />
          ) : null}
          <ChatPanel
            messages={state.messages.filter((m) => m.kind !== "private")}
            chatEnabled={s.chat_enabled && !closed}
            canModerate={mod && !closed}
            onSend={(kind, body) => act(() => live.send(tenantId, sessionId, kind, body))}
            onHide={(id) => void act(() => live.hide(tenantId, sessionId, id))}
            onAnswered={(id) => void act(() => live.answered(tenantId, sessionId, id))}
          />
          <PollsPanel
            polls={state.polls}
            canModerate={mod && !closed}
            onCreate={(input) => act(() => live.createPoll(tenantId, sessionId, input))}
            onVote={(pid, options) => void act(() => live.vote(tenantId, sessionId, pid, options))}
            onOpen={(pid) => void act(() => live.openPoll(tenantId, sessionId, pid))}
            onClose={(pid) => void act(() => live.closePoll(tenantId, sessionId, pid))}
          />
        </div>
      </div>
    </main>
  );
}

/** A device error in words a learner can act on. */
export function mediaError(err: unknown): string {
  const name = err instanceof Error ? err.name : "";
  if (name === "NotFoundError" || name === "OverconstrainedError")
    return tr("میکروفون یا دوربینی روی این دستگاه پیدا نشد.", "No microphone or camera was found on this device.");
  if (name === "NotReadableError")
    return tr("میکروفون یا دوربین در اختیار برنامه دیگری است.", "Another app is using the microphone or camera.");
  if (name === "NotAllowedError" || name === "SecurityError")
    return tr("اجازه دسترسی به میکروفون، دوربین یا صفحه داده نشد. از تنظیمات مرورگر اجازه دهید.", "Access to the microphone, camera or screen was refused. Allow it in the browser settings.");
  return tr(`روشن کردن میکروفون، دوربین یا اشتراک صفحه انجام نشد (${name || "خطا"}).`, `Could not turn on the microphone, camera or screen share (${name || "error"}).`);
}

function ConnBadge({ conn }: { conn: Conn }) {
  const text = {
    idle: tr("وصل نیستید", "Not connected"),
    connecting: tr("در حال اتصال…", "Connecting…"),
    connected: tr("به کلاس وصل هستید", "You are in the class"),
    reconnecting: tr("اتصال قطع شد؛ در حال اتصال دوباره…", "Connection lost; reconnecting…"),
  }[conn];
  return <Badge tone={conn === "connected" ? "success" : conn === "reconnecting" ? "danger" : "neutral"}>{text}</Badge>;
}

function MediaButton({
  on,
  allowed,
  onClick,
  label,
  icons,
}: {
  on: boolean;
  allowed: boolean;
  onClick: () => void;
  label: [string, string];
  /** [shown while off, shown while on]: decorative, the label says the action. */
  icons: [React.ReactNode, React.ReactNode];
}) {
  return (
    <Button variant={on ? "primary" : "secondary"} aria-pressed={on} disabled={!allowed && !on} onClick={onClick} title={allowed ? undefined : tr("معلم این امکان را برای شما باز نکرده است.", "Your teacher has not allowed this.")}>
      <span aria-hidden="true" className="[&_svg]:size-4">
        {on ? icons[1] : icons[0]}
      </span>
      {on ? label[1] : label[0]}
    </Button>
  );
}

function Lobby({ state, onStart, onJoin }: { state: LiveState; onStart: () => void; onJoin: () => void }) {
  const s = state.session;
  if (s.status === "scheduled" && state.me.can_moderate) {
    return (
      <Panel title={tr("کلاس هنوز شروع نشده است", "The class has not started")}>
        <p className="text-sm text-text-muted">{tr("با شروع کلاس، دانش‌آموزان می‌توانند وارد شوند.", "Once you start the class, students can join.")}</p>
        <div className="flex flex-wrap gap-2">
          <Button onClick={onStart}>{tr("شروع کلاس و ورود", "Start the class and enter")}</Button>
          <Button variant="ghost" onClick={onJoin}>
            {tr("ورود بدون شروع (آزمایش صدا و تصویر)", "Enter without starting (test audio and video)")}
          </Button>
        </div>
      </Panel>
    );
  }
  if (s.status === "scheduled") {
    return (
      <Panel title={tr("منتظر معلم", "Waiting for the teacher")}>
        <p className="text-sm text-text-muted" role="status">
          {tr("هنوز معلم کلاس را شروع نکرده است. این صفحه خودکار به‌روز می‌شود.", "The teacher has not started the class yet. This page updates by itself.")}
        </p>
      </Panel>
    );
  }
  return (
    <Panel title={tr("ورود به کلاس", "Join the class")}>
      <p className="text-sm text-text-muted">
        {tr("با ورود، صدای کلاس پخش می‌شود. میکروفون و دوربین شما خاموش می‌ماند تا خودتان روشن کنید.", "Joining plays the class audio. Your microphone and camera stay off until you turn them on.")}
      </p>
      <div>
        <Button onClick={onJoin}>{tr("ورود به کلاس", "Join the class")}</Button>
      </div>
    </Panel>
  );
}

function ConsentBar({ consent, onDecide }: { consent: RecordingConsent; onDecide: (d: "granted" | "withdrawn") => void }) {
  const granted = consent.decision === "granted";
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-md)] border p-3 text-sm ${granted ? "border-success/40 bg-success-bg" : "border-info/40 bg-info-bg"}`}
      role="region"
      aria-label={tr("رضایت ضبط", "Recording consent")}
    >
      <p className="flex min-w-0 flex-1 items-start gap-2">
        <ShieldCheck aria-hidden="true" className={`mt-0.5 size-4 shrink-0 ${granted ? "text-success" : "text-info"}`} />
        <span>
        {granted
          ? tr("شما با ضبط این کلاس موافقت کرده‌اید. هر زمان می‌توانید آن را پس بگیرید.", "You agreed to this class being recorded. You can withdraw at any time.")
          : tr(
              "این کلاس فقط با رضایت همه شرکت‌کنندگان ضبط می‌شود. فایل ضبط فقط در اختیار مدرسه است و پس از مدت نگهداری حذف می‌شود.",
              "This class is recorded only if everyone agrees. The recording stays with the school and is deleted after the retention period.",
            )}
        </span>
      </p>
      <Button variant={granted ? "secondary" : "primary"} onClick={() => onDecide(granted ? "withdrawn" : "granted")}>
        {granted ? tr("پس گرفتن رضایت", "Withdraw consent") : tr("موافقم", "I agree")}
      </Button>
    </div>
  );
}

// --- Video stage ----------------------------------------------------------------------------

export function Stage({ room, names }: { room: Room; names: Map<string, { display_name: string }> }) {
  const people: Participant[] = [room.localParticipant, ...Array.from(room.remoteParticipants.values())];
  const screens = people.filter((p) => p.getTrackPublication(Track.Source.ScreenShare)?.track);
  return (
    <section aria-label={tr("تصویر کلاس", "Class video")} className="flex flex-col gap-3">
      {screens.map((p) => (
        <VideoTile key={`${p.identity}-screen`} participant={p} source={Track.Source.ScreenShare} label={`${nameOf(p, names)} · ${tr("صفحه", "screen")}`} large />
      ))}
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {people.map((p) => (
          <li key={p.identity}>
            <VideoTile participant={p} source={Track.Source.Camera} label={nameOf(p, names)} />
          </li>
        ))}
      </ul>
      {Array.from(room.remoteParticipants.values()).map((p) => (
        <RemoteAudio key={`${p.identity}-audio`} participant={p} />
      ))}
    </section>
  );
}

function nameOf(p: Participant, names: Map<string, { display_name: string }>): string {
  // LiveKit carries no names: the identity is the participant id, labelled from the API roster.
  if (p.isLocal) return tr("شما", "You");
  return names.get(p.identity)?.display_name ?? tr("شرکت‌کننده", "Participant");
}

function VideoTile({ participant, source, label, large = false }: { participant: Participant; source: Track.Source; label: string; large?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  const track = participant.getTrackPublication(source)?.track;
  const muted = participant.getTrackPublication(source)?.isMuted ?? true;
  const micOn = !!participant.getTrackPublication(Track.Source.Microphone)?.track && !participant.getTrackPublication(Track.Source.Microphone)?.isMuted;
  // Muting unmounts the <video>; unmuting mounts a new one for the same track, which needs attaching too.
  useEffect(() => {
    const el = ref.current;
    if (!track || !el) return;
    track.attach(el);
    return () => {
      track.detach(el);
    };
  }, [track, muted]);
  return (
    <figure
      className={`relative overflow-hidden rounded-[var(--radius-md)] border bg-black transition-shadow ${participant.isSpeaking ? "border-success ring-2 ring-success" : "border-border"} ${large ? "aspect-video w-full" : "aspect-video"}`}
    >
      {track && !muted ? (
        <video ref={ref} autoPlay playsInline muted={participant.isLocal} className="size-full object-contain" />
      ) : (
        <div className="grid size-full place-items-center gap-1 text-sm text-white/75">
          <span className="flex flex-col items-center gap-1.5">
            <VideoOff aria-hidden="true" className="size-6" />
            {tr("بدون تصویر", "No video")}
          </span>
        </div>
      )}
      <figcaption className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-2 bg-gradient-to-t from-black/80 to-black/40 px-2 py-1.5 text-xs text-white">
        <span className="truncate">{label}</span>
        <span role="img" aria-label={micOn ? tr("میکروفون روشن", "Mic on") : tr("میکروفون خاموش", "Mic off")} className={micOn ? "text-white" : "text-white/80"}>
          {micOn ? <Mic aria-hidden="true" className="size-3.5" /> : <MicOff aria-hidden="true" className="size-3.5" />}
        </span>
      </figcaption>
    </figure>
  );
}

function RemoteAudio({ participant }: { participant: RemoteParticipant }) {
  const ref = useRef<HTMLAudioElement>(null);
  const track = participant.getTrackPublication(Track.Source.Microphone)?.track;
  const screenAudio = participant.getTrackPublication(Track.Source.ScreenShareAudio)?.track;
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const attached = [track, screenAudio].filter((t) => t !== undefined);
    attached.forEach((t) => t.attach(el));
    return () => attached.forEach((t) => t.detach(el));
  }, [track, screenAudio]);
  return <audio ref={ref} autoPlay />;
}
