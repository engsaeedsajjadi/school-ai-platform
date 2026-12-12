import { AudioSession, LiveKitRoom, registerGlobals, useConnectionState, useDataChannel, useLocalParticipant, useTracks, VideoTrack, isTrackReference } from "@livekit/react-native";
import { must, type Schemas } from "@school/api-client";
import { getRandomBytes } from "expo-crypto";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { ConnectionQuality, ConnectionState, ParticipantEvent, Track } from "livekit-client";
import { useCallback, useEffect, useRef, useState } from "react";
import { FlatList, View } from "react-native";

import { useT } from "@/src/i18n";
import { clientMsgId, parseSignal, rejoinDelay, SIGNAL_TOPIC } from "@/src/live";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Badge, Banner, Button, Card, errorText, Field, Screen, Section, Text } from "@/src/ui";

registerGlobals();

type Join = Schemas["JoinOut"];
type State = Schemas["StateOut"];
type Poll = Schemas["PollOut"];
type LiveMessage = Schemas["school_api__modules__live__schemas__MessageOut"];

const SAFETY_REFRESH_MS = 20_000;
const QUALITY: Partial<Record<ConnectionQuality, "excellent" | "good" | "poor" | "lost">> = {
  [ConnectionQuality.Excellent]: "excellent",
  [ConnectionQuality.Good]: "good",
  [ConnectionQuality.Poor]: "poor",
  [ConnectionQuality.Lost]: "lost",
};

export default function LiveClass() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t } = useT();
  const router = useRouter();
  const { session, tenantId } = useSignedIn();
  const [join, setJoin] = useState<Join | null>(null);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const leaving = useRef(false);
  const retry = useRef<ReturnType<typeof setTimeout> | null>(null);

  const doJoin = useCallback(
    () =>
      must(session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/join", { params: { path: { tenant_id: tenantId, session_id: id } } })).then(
        (j) => {
          setJoinError(null);
          setJoin(j);
          setAttempt(0);
        },
        (e: unknown) => {
          setJoin(null);
          setJoinError(errorText(e, t));
        },
      ),
    [session, tenantId, id, t],
  );

  useEffect(() => {
    void AudioSession.startAudioSession();
    void doJoin();
    return () => {
      leaving.current = true;
      if (retry.current) clearTimeout(retry.current);
      void AudioSession.stopAudioSession();
    };
  }, [doJoin]);

  /** The room dropped for good (not one of LiveKit's own quick reconnects): ask the API for a fresh token and go back in. */
  const onDropped = () => {
    if (leaving.current) return;
    setJoin(null);
    const n = attempt + 1;
    setAttempt(n);
    retry.current = setTimeout(() => void doJoin(), rejoinDelay(n));
  };

  return (
    <>
      <Stack.Screen options={{ title: join?.room_kind === "breakout" ? t("اتاق گروهی", "Breakout room") : t("کلاس زنده", "Live class"), gestureEnabled: false }} />
      {join ? (
        <LiveKitRoom serverUrl={join.url} token={join.token} connect audio={false} video={false} onDisconnected={onDropped} onError={() => undefined}>
          <Room sessionId={id} join={join} onLeave={() => { leaving.current = true; router.back(); }} />
        </LiveKitRoom>
      ) : (
        <Screen>
          {joinError ? (
            <>
              <Banner tone="danger" text={joinError} />
              <Button label={t("دوباره تلاش کنید", "Try again")} onPress={() => void doJoin()} />
            </>
          ) : (
            <Text muted>{attempt ? t("اتصال قطع شد؛ دوباره وصل می‌شویم…", "Connection lost; reconnecting…") : t("در حال ورود به کلاس…", "Joining the class…")}</Text>
          )}
        </Screen>
      )}
    </>
  );
}

function Room({ sessionId, join, onLeave }: { sessionId: string; join: Join; onLeave: () => void }) {
  const { t, num } = useT();
  const th = useTheme();
  const { session, tenantId } = useSignedIn();
  const path = { params: { path: { tenant_id: tenantId, session_id: sessionId } } };
  const conn = useConnectionState();
  const { localParticipant, isMicrophoneEnabled, isCameraEnabled } = useLocalParticipant();
  const tracks = useTracks([Track.Source.Camera, Track.Source.ScreenShare], { onlySubscribed: false });
  const [state, setState] = useState<State | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"chat" | "polls">("chat");
  const [draft, setDraft] = useState("");
  const [asQuestion, setAsQuestion] = useState(false);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState<Schemas["ConsentOut"] | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const loadState = useCallback(
    () =>
      must(session.api.GET("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/state", { params: { path: { tenant_id: tenantId, session_id: sessionId } } })).then(
        (st) => setState(st),
        (e: unknown) => setError(errorText(e, t)),
      ),
    [session, tenantId, sessionId, t],
  );

  useEffect(() => {
    void loadState();
    must(session.api.GET("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/recording-consent", { params: { path: { tenant_id: tenantId, session_id: sessionId } } })).then(setConsent, () => undefined);
    const every = setInterval(() => void loadState(), SAFETY_REFRESH_MS);
    return () => {
      clearInterval(every);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [loadState, session, tenantId, sessionId]);

  // The API nudges over the data channel; bursts become one state read.
  useDataChannel(SIGNAL_TOPIC, (msg) => {
    if (msg.from !== undefined || !parseSignal(msg.payload, sessionId) || timer.current) return;
    timer.current = setTimeout(() => {
      timer.current = null;
      void loadState();
    }, 250);
  });

  // Tell the class's host how this connection is doing (shown on the teacher's panel).
  useEffect(() => {
    let last: string | undefined;
    const onQuality = (q: ConnectionQuality) => {
      const quality = QUALITY[q];
      if (!quality || quality === last) return;
      last = quality;
      void session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/quality", { ...path, body: { quality } }).catch(() => undefined);
    };
    localParticipant.on(ParticipantEvent.ConnectionQualityChanged, onQuality);
    return () => {
      localParticipant.off(ParticipantEvent.ConnectionQualityChanged, onQuality);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [localParticipant, session, sessionId]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await loadState();
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  const can = (source: string) => join.sources.includes(source);
  const me = state?.me;
  const s = state?.session;
  const messages = (state?.messages ?? []).filter((m: LiveMessage) => !m.hidden);

  const send = () =>
    act(async () => {
      const body = draft.trim();
      if (!body) return;
      await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/messages", {
          ...path,
          body: { body, kind: asQuestion ? "question" : "chat", client_msg_id: clientMsgId(getRandomBytes) },
        }),
      );
      setDraft("");
      setAsQuestion(false);
    });

  const vote = (p: Poll, optionId: string) =>
    act(() =>
      must(
        session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/polls/{poll_id}/vote", {
          params: { path: { tenant_id: tenantId, session_id: sessionId, poll_id: p.id } },
          body: { option_ids: p.multiple ? toggle(p.my_option_ids, optionId) : [optionId] },
        }),
      ),
    );

  const decide = (decision: "granted" | "withdrawn") =>
    consent &&
    act(async () =>
      setConsent(
        await must(
          session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/recording-consent", { ...path, body: { decision, policy_version: consent.policy_version } }),
        ),
      ),
    );

  const reconnecting = conn === ConnectionState.Reconnecting || conn === ConnectionState.SignalReconnecting;
  const videos = tracks.filter(isTrackReference);

  return (
    <Screen>
      {reconnecting ? <Banner text={t("اتصال ضعیف است؛ در حال اتصال دوباره…", "Weak connection; reconnecting…")} /> : null}
      {conn === ConnectionState.Connecting ? <Text muted>{t("در حال اتصال…", "Connecting…")}</Text> : null}
      {error ? <Banner tone="danger" text={error} /> : null}
      {state?.recording ? <Banner tone="danger" text={t("این کلاس در حال ضبط است.", "This class is being recorded.")} /> : null}
      {s ? (
        <Card>
          <Text bold size="title">{s.title}</Text>
          <Text muted size="caption">
            {[s.subject_name, s.teacher_name, `${num(s.connected_count)} ${t("نفر حاضر", "connected")}`].filter(Boolean).join(" · ")}
          </Text>
        </Card>
      ) : null}

      {consent && s?.recording_allowed && consent.decision !== "granted" ? (
        <Card>
          <Text>{t("معلم ممکن است این کلاس را ضبط کند. ضبط فقط با رضایت شما انجام می‌شود.", "The teacher may record this class. Recording happens only with your consent.")}</Text>
          <Button label={t("رضایت می‌دهم", "I consent")} variant="secondary" busy={busy} onPress={() => void decide("granted")} />
        </Card>
      ) : null}
      {consent?.decision === "granted" ? (
        <Button label={t("پس گرفتن رضایت ضبط", "Withdraw recording consent")} variant="secondary" busy={busy} onPress={() => void decide("withdrawn")} />
      ) : null}

      <View style={{ gap: th.space.sm }}>
        {videos.length ? (
          videos.map((tr) => (
            <View key={`${tr.participant.identity}:${tr.source}`} style={{ aspectRatio: 16 / 9, borderRadius: th.radius.md, overflow: "hidden", backgroundColor: th.c.surfaceMuted }}>
              <VideoTrack trackRef={tr} style={{ flex: 1 }} objectFit={tr.source === Track.Source.ScreenShare ? "contain" : "cover"} />
              <View style={{ position: "absolute", bottom: 6, start: 6 }}>
                <Badge label={tr.participant.name || tr.participant.identity} />
              </View>
            </View>
          ))
        ) : (
          <Text muted>{t("هنوز تصویری پخش نمی‌شود؛ صدای کلاس را می‌شنوید.", "No video yet; you can hear the class.")}</Text>
        )}
      </View>

      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: th.space.sm }}>
        {can("microphone") ? (
          <Button
            label={isMicrophoneEnabled ? t("قطع میکروفون", "Mute") : t("روشن کردن میکروفون", "Unmute")}
            variant="secondary"
            onPress={() => void localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled).catch((e: unknown) => setError(errorText(e, t)))}
          />
        ) : null}
        {can("camera") ? (
          <Button
            label={isCameraEnabled ? t("خاموش کردن دوربین", "Camera off") : t("روشن کردن دوربین", "Camera on")}
            variant="secondary"
            onPress={() => void localParticipant.setCameraEnabled(!isCameraEnabled).catch((e: unknown) => setError(errorText(e, t)))}
          />
        ) : null}
        {me && me.role === "student" ? (
          <Button
            label={me.hand_raised ? t("پایین آوردن دست", "Lower hand") : t("بالا بردن دست", "Raise hand")}
            variant="secondary"
            busy={busy}
            onPress={() =>
              void act(() =>
                me.hand_raised
                  ? must(session.api.DELETE("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/hands", path))
                  : must(session.api.POST("/api/v1/tenants/{tenant_id}/live-sessions/{session_id}/hands", path)),
              )
            }
          />
        ) : null}
        <Button label={t("خروج", "Leave")} variant="danger" onPress={onLeave} />
      </View>

      {me?.can_moderate && state?.hands.length ? (
        <Section title={t("دست‌های بالا", "Raised hands")}>
          {state.hands.map((h) => (
            <Text key={h.participant_id}>✋ {h.display_name}</Text>
          ))}
        </Section>
      ) : null}

      <View style={{ flexDirection: "row", gap: th.space.sm }} accessibilityRole="tablist">
        <Button label={t("گفتگو", "Chat")} variant={tab === "chat" ? "primary" : "secondary"} onPress={() => setTab("chat")} />
        <Button label={`${t("نظرسنجی", "Polls")}${state?.polls.some((p) => p.status === "open") ? " •" : ""}`} variant={tab === "polls" ? "primary" : "secondary"} onPress={() => setTab("polls")} />
      </View>

      {tab === "chat" ? (
        <>
          <FlatList
            scrollEnabled={false}
            data={messages}
            keyExtractor={(m) => m.id}
            ListEmptyComponent={<Text muted>{t("هنوز پیامی نیست.", "No messages yet.")}</Text>}
            renderItem={({ item: m }) => (
              <View style={{ paddingVertical: th.space.xs }}>
                <Text size="caption" muted>
                  {m.sender_name}
                  {m.kind === "question" ? t(" · پرسش", " · question") : m.kind === "announcement" ? t(" · اطلاعیه", " · announcement") : ""}
                  {m.answered_at ? t(" · پاسخ داده شد", " · answered") : ""}
                </Text>
                <Text>{m.body}</Text>
              </View>
            )}
          />
          {s?.chat_enabled !== false ? (
            <>
              <Field label={t("پیام شما", "Your message")} value={draft} onChangeText={setDraft} maxLength={1000} />
              <View style={{ flexDirection: "row", gap: th.space.sm }}>
                <Button label={asQuestion ? t("پرسش ✓", "Question ✓") : t("به‌صورت پرسش", "As a question")} variant="secondary" onPress={() => setAsQuestion((q) => !q)} />
                <Button label={t("ارسال", "Send")} busy={busy} disabled={!draft.trim()} onPress={() => void send()} />
              </View>
            </>
          ) : (
            <Text muted>{t("گفتگو در این کلاس بسته است.", "Chat is closed in this class.")}</Text>
          )}
        </>
      ) : (
        (state?.polls ?? []).filter((p) => p.status !== "draft").map((p) => (
          <Card key={p.id}>
            <Text bold>{p.question}</Text>
            {p.options.map((o) => {
              const mine = p.my_option_ids.includes(o.id);
              return (
                <Button
                  key={o.id}
                  label={`${mine ? "✓ " : ""}${o.text}${o.votes !== null && o.votes !== undefined ? ` (${num(o.votes)})` : ""}`}
                  variant={mine ? "primary" : "secondary"}
                  disabled={p.status !== "open"}
                  busy={busy}
                  onPress={() => void vote(p, o.id)}
                />
              );
            })}
            <Text size="caption" muted>{p.status === "open" ? t("باز", "Open") : t("بسته شد", "Closed")}</Text>
          </Card>
        ))
      )}
    </Screen>
  );
}

function toggle(list: string[], id: string): string[] {
  return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
}
