"use client";

import { Room, RoomEvent } from "livekit-client";
import { useCallback, useEffect, useReducer, useRef, useState } from "react";

import { Alert, Badge, Button, Field } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { liveGuest, type GuestJoin, type GuestSelf } from "@/lib/live";
import { messageFor } from "@/lib/messages";

import { Stage } from "./LiveRoom";

/** Where this tab keeps its guest credential; sessionStorage dies with the tab. */
export const GUEST_STORE = "school.live-guest";
const POLL_MS = 5_000;
const NO_NAMES = new Map<string, { display_name: string }>();

type Stored = { invite: string; token: string };

function readStored(): Stored | null {
  try {
    const raw = sessionStorage.getItem(GUEST_STORE);
    const v = raw ? (JSON.parse(raw) as Partial<Stored>) : null;
    return v && typeof v.invite === "string" && typeof v.token === "string" ? { invite: v.invite, token: v.token } : null;
  } catch {
    return null;
  }
}

const errText = (err: unknown) => messageFor(err instanceof ApiError ? err.code : "internal_error");

/**
 * The guest's whole visit (REM-008, D-102): ask to enter with a display name, wait until a teacher
 * admits, then audio and video only. There is no chat, file list or roster here, by design.
 */
export function GuestRoom({ inviteToken }: { inviteToken: string | null }) {
  // Rendered on the client only (the page waits for the fragment), so storage is readable here.
  const [token, setToken] = useState<string | null>(() => {
    const stored = readStored();
    return stored && (!inviteToken || stored.invite === inviteToken) ? stored.token : null;
  });
  const [me, setMe] = useState<GuestSelf | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [room, setRoom] = useState<Room | null>(null);
  const [sources, setSources] = useState<GuestJoin["sources"]>([]);
  const [, bump] = useReducer((n: number) => n + 1, 0);
  const joining = useRef(false);

  const refresh = useCallback(async (t: string) => {
    try {
      setMe(await liveGuest.me(t));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        sessionStorage.removeItem(GUEST_STORE);
        setToken(null);
        setMe(null);
      }
      setError(errText(err));
    }
  }, []);

  useEffect(() => {
    if (!token) return;
    const first = window.setTimeout(() => void refresh(token), 0);
    const timer = window.setInterval(() => void refresh(token), POLL_MS);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, [token, refresh]);

  // Join once admitted and the class is live; leave when the teacher removes or ends it.
  useEffect(() => {
    if (!token || !me) return;
    const canJoin = me.status === "admitted" && me.session_status === "live";
    if (!canJoin && room) {
      // The Disconnected handler clears the room and re-reads the status.
      void room.disconnect();
      return;
    }
    if (!canJoin || room || joining.current) return;
    joining.current = true;
    const r = new Room({ adaptiveStream: true, dynacast: true });
    r.on(RoomEvent.TrackSubscribed, bump)
      .on(RoomEvent.TrackUnsubscribed, bump)
      .on(RoomEvent.TrackMuted, bump)
      .on(RoomEvent.TrackUnmuted, bump)
      .on(RoomEvent.LocalTrackPublished, bump)
      .on(RoomEvent.LocalTrackUnpublished, bump)
      .on(RoomEvent.ParticipantConnected, bump)
      .on(RoomEvent.ParticipantDisconnected, bump)
      .on(RoomEvent.Disconnected, () => {
        setRoom(null);
        void refresh(token);
      });
    liveGuest
      .join(token)
      .then(async (info) => {
        await r.connect(info.url, info.token);
        setSources(info.sources);
        setRoom(r);
        setError(null);
      })
      .catch((err: unknown) => setError(errText(err)))
      .finally(() => {
        joining.current = false;
      });
  }, [token, me, room, refresh]);

  useEffect(() => () => void room?.disconnect(), [room]);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!inviteToken) return;
    setBusy(true);
    setError(null);
    try {
      const got = await liveGuest.request(inviteToken, name.trim());
      sessionStorage.setItem(GUEST_STORE, JSON.stringify({ invite: inviteToken, token: got.guest_token }));
      setToken(got.guest_token);
      setMe(got);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? tr("این پیوند دعوت معتبر نیست یا منقضی شده است.", "This invite link is not valid or has expired.") : errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggle(source: "microphone" | "camera") {
    if (!room) return;
    const lp = room.localParticipant;
    try {
      if (source === "microphone") await lp.setMicrophoneEnabled(!lp.isMicrophoneEnabled);
      else await lp.setCameraEnabled(!lp.isCameraEnabled);
    } catch {
      setError(tr("دسترسی به میکروفون یا دوربین داده نشد.", "Microphone or camera access was not given."));
    }
    bump();
  }

  function leave() {
    void room?.disconnect();
    sessionStorage.removeItem(GUEST_STORE);
    setRoom(null);
    setToken(null);
    setMe(null);
  }

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-col gap-4 p-4">
      <h1 className="text-xl font-bold">{me ? me.session_title : tr("ورود مهمان به کلاس زنده", "Join a live class as a guest")}</h1>
      {error ? <Alert>{error}</Alert> : null}

      {!token ? (
        inviteToken ? (
          <form onSubmit={ask} className="flex max-w-md flex-col gap-3">
            <p className="text-sm text-text-muted">
              {tr(
                "نام خود را بنویسید. معلم باید ورود شما را تأیید کند و همه حاضران حضور شما را می‌بینند.",
                "Enter your name. A teacher must admit you, and everyone in the class sees that you are there.",
              )}
            </p>
            <Field id="guest-name" label={tr("نام نمایشی", "Display name")} value={name} minLength={2} maxLength={80} required onChange={(e) => setName(e.target.value)} />
            <Button type="submit" busy={busy} disabled={name.trim().length < 2}>
              {tr("درخواست ورود", "Ask to join")}
            </Button>
          </form>
        ) : (
          <Alert>{tr("پیوند دعوت ناقص است. پیوند کامل را از معلم بگیرید.", "The invite link is incomplete. Ask the teacher for the full link.")}</Alert>
        )
      ) : me ? (
        <GuestStatusView me={me} inClass={room !== null} />
      ) : null}

      {room ? (
        <>
          <div className="flex flex-wrap gap-2" role="toolbar" aria-label={tr("کنترل‌ها", "Controls")}>
            {sources.includes("microphone") ? (
              <Button variant="ghost" aria-pressed={room.localParticipant.isMicrophoneEnabled} onClick={() => void toggle("microphone")}>
                {room.localParticipant.isMicrophoneEnabled ? tr("قطع میکروفون", "Mute") : tr("روشن کردن میکروفون", "Unmute")}
              </Button>
            ) : null}
            {sources.includes("camera") ? (
              <Button variant="ghost" aria-pressed={room.localParticipant.isCameraEnabled} onClick={() => void toggle("camera")}>
                {room.localParticipant.isCameraEnabled ? tr("خاموش کردن دوربین", "Camera off") : tr("روشن کردن دوربین", "Camera on")}
              </Button>
            ) : null}
            <Button variant="ghost" onClick={leave}>
              {tr("خروج", "Leave")}
            </Button>
          </div>
          <Stage room={room} names={NO_NAMES} />
        </>
      ) : null}
    </main>
  );
}

function GuestStatusView({ me, inClass }: { me: GuestSelf; inClass: boolean }) {
  if (me.status === "denied" || me.status === "removed")
    return <Alert>{tr("معلم ورود شما را نپذیرفت یا شما را از کلاس خارج کرد.", "The teacher did not admit you, or removed you from the class.")}</Alert>;
  if (me.session_status === "ended" || me.session_status === "cancelled") return <Alert>{tr("این کلاس به پایان رسیده است.", "This class has ended.")}</Alert>;
  if (me.status === "waiting")
    return (
      <p role="status" className="flex items-center gap-2">
        <Badge>{tr("در انتظار", "Waiting")}</Badge>
        {tr("منتظر تأیید معلم هستید. این صفحه را باز نگه دارید.", "Waiting for a teacher to admit you. Keep this page open.")}
      </p>
    );
  if (me.session_status !== "live") return <p role="status">{tr("پذیرفته شدید. کلاس هنوز شروع نشده است.", "You are admitted. The class has not started yet.")}</p>;
  return inClass ? (
    <p role="status" className="flex items-center gap-2">
      <Badge tone="success">{tr("در کلاس", "In class")}</Badge>
      {me.display_name}
    </p>
  ) : (
    <p role="status">{tr("در حال اتصال…", "Connecting…")}</p>
  );
}
