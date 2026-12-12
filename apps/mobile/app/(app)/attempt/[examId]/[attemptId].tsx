/**
 * Taking an exam. Answers are written to the phone first and sent shortly after (ExamAttempt in
 * @school/api-client), so a lost connection or a closed app loses nothing; the clock counts by the
 * server's time and a monotonic clock, so changing the phone's clock changes nothing (ADR-0023).
 */
import { ExamAttempt, must, type SaveState } from "@school/api-client";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, AppState, Image, Pressable, View } from "react-native";

import { AnswerInput, formatRemaining, type Resp } from "@/src/exam/AnswerInput";
import { useT } from "@/src/i18n";
import { onReconnect } from "@/src/net";
import { useSignedIn } from "@/src/session";
import { kv } from "@/src/storage";
import { useTheme } from "@/src/theme";
import { Banner, Button, Card, ErrorView, Screen, Skeleton, Text } from "@/src/ui";

export default function TakeExam() {
  const { examId, attemptId } = useLocalSearchParams<{ examId: string; attemptId: string }>();
  const { t, num } = useT();
  const th = useTheme();
  const router = useRouter();
  const { session, tenantId } = useSignedIn();
  const [attempt, setAttempt] = useState<ExamAttempt | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [save, setSave] = useState<SaveState>("idle");
  const [index, setIndex] = useState(0);
  const [, setTick] = useState(0);
  const [values, setValues] = useState<Record<string, Resp>>({});
  const [finishing, setFinishing] = useState(false);
  const finished = useRef(false);
  const finishRef = useRef<() => Promise<void>>(async () => undefined);

  const load = useCallback(
    () =>
      ExamAttempt.open({ session, tenantId, store: kv, onChange: setSave }, examId, attemptId).then(
        (a) => {
          setError(null);
          setValues(Object.fromEntries(a.paper.questions.map((q) => [q.exam_question_id, a.response(q.exam_question_id)])));
          setAttempt(a);
          setSave(a.state);
        },
        (e: unknown) => setError(e),
      ),
    [session, tenantId, examId, attemptId],
  );
  const open = () => {
    setError(null);
    void load();
  };

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => () => attempt?.close(), [attempt]);

  useEffect(() => {
    if (!attempt) return;
    const off = onReconnect(() => attempt.online());
    const app = AppState.addEventListener("change", (s) => s === "active" && attempt.online());
    const timer = setInterval(() => {
      setTick((n) => n + 1);
      if (attempt.state !== "closed" && attempt.remainingMs() <= 0) void finishRef.current();
    }, 1000);
    return () => {
      off();
      app.remove();
      clearInterval(timer);
    };
  }, [attempt]);

  const finish = useCallback(async () => {
    if (!attempt || finished.current) return;
    finished.current = true;
    setFinishing(true);
    try {
      await attempt.finish();
      router.replace(`/exam/${examId}`);
    } catch (e) {
      finished.current = false;
      setError(e);
    } finally {
      setFinishing(false);
    }
  }, [attempt, router, examId]);

  const remaining = attempt ? attempt.remainingMs() : 0;
  // Time is up: hand the paper in. Called from the clock's tick, not from render.
  useEffect(() => {
    finishRef.current = finish;
  });

  if (error && !attempt) return <Screen><ErrorView error={error} onRetry={open} /></Screen>;
  if (!attempt) return <Screen><Skeleton lines={4} /></Screen>;

  const qs = attempt.paper.questions;
  const q = qs[index]!;
  const answered = qs.filter((x) => values[x.exam_question_id] !== null && values[x.exam_question_id] !== undefined).length;
  const closed = save === "closed";
  const low = remaining < 60_000;
  const saveText: Record<SaveState, string> = {
    idle: "",
    saving: t("در حال ذخیره…", "Saving…"),
    saved: t("ذخیره شد", "Saved"),
    offline: t("بدون اتصال: پاسخ‌ها روی گوشی نگه داشته شده‌اند و بعد فرستاده می‌شوند.", "Offline: answers are kept on the phone and will be sent."),
    error: t("ذخیره نشد؛ دوباره تلاش می‌شود.", "Not saved yet; trying again."),
    closed: t("این آزمون بسته شده است.", "This attempt is closed."),
  };

  const change = (r: Resp) => {
    setValues((v) => ({ ...v, [q.exam_question_id]: r }));
    void attempt.answer(q.exam_question_id, r);
  };

  const confirmFinish = () =>
    Alert.alert(
      t("پایان آزمون", "Hand in"),
      t(`به ${num(answered)} از ${num(qs.length)} سؤال پاسخ داده‌اید. پس از پایان، تغییر ممکن نیست.`, `You answered ${answered} of ${qs.length}. You cannot change answers afterwards.`),
      [
        { text: t("ادامه آزمون", "Keep working"), style: "cancel" },
        { text: t("پایان", "Hand in"), style: "destructive", onPress: () => void finish() },
      ],
    );

  return (
    <Screen
      footer={
        <View style={{ flexDirection: "row", gap: th.space.sm, padding: th.space.md, borderTopWidth: 1, borderColor: th.c.border, backgroundColor: th.c.surface }}>
          <View style={{ flex: 1 }}>
            <Button label={t("قبلی", "Previous")} variant="secondary" disabled={index === 0} onPress={() => setIndex(index - 1)} />
          </View>
          <View style={{ flex: 1 }}>
            {index < qs.length - 1 ? (
              <Button label={t("بعدی", "Next")} variant="secondary" onPress={() => setIndex(index + 1)} />
            ) : (
              <Button testID="finish" label={t("پایان آزمون", "Hand in")} busy={finishing} disabled={closed} onPress={confirmFinish} />
            )}
          </View>
        </View>
      }
    >
      <Stack.Screen options={{ title: attempt.paper.exam_title }} />
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text
          size="heading"
          tone={low ? "danger" : "primary"}
          accessibilityRole="timer"
          accessibilityLabel={t("زمان باقی‌مانده", "Time left")}
          accessibilityLiveRegion={low ? "assertive" : "none"}
        >
          {formatRemaining(remaining, num)}
        </Text>
        <Text size="caption" muted>
          {t(`${num(answered)} از ${num(qs.length)} پاسخ داده شده`, `${answered} of ${qs.length} answered`)}
        </Text>
      </View>
      {saveText[save] ? <Banner tone={save === "error" || save === "closed" ? "danger" : "neutral"} text={saveText[save]} /> : null}
      {error ? <ErrorView error={error} /> : null}

      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: th.space.xs }} accessibilityLabel={t("فهرست سؤال‌ها", "Questions")}>
        {qs.map((x, i) => {
          const done = values[x.exam_question_id] !== null && values[x.exam_question_id] !== undefined;
          const here = i === index;
          return (
            <Pressable
              key={x.exam_question_id}
              accessibilityRole="button"
              accessibilityLabel={t(`سؤال ${num(x.number)}${done ? "، پاسخ داده شده" : ""}`, `Question ${x.number}${done ? ", answered" : ""}`)}
              accessibilityState={{ selected: here }}
              onPress={() => setIndex(i)}
              style={{
                width: th.touchTarget,
                height: th.touchTarget,
                borderRadius: th.radius.sm,
                alignItems: "center",
                justifyContent: "center",
                borderWidth: here ? 2 : 1,
                borderColor: here ? th.c.primary : th.c.border,
                backgroundColor: done ? th.c.surfaceMuted : th.c.surface,
              }}
            >
              <Text bold={here}>{num(x.number)}</Text>
            </Pressable>
          );
        })}
      </View>

      <Card>
        <Text size="caption" muted>
          {t(`سؤال ${num(q.number)} · ${num(q.points)} نمره`, `Question ${q.number} · ${q.points} points`)}
        </Text>
        <Text size="title">{q.prompt}</Text>
        {q.image ? <QuestionImage key={q.image.id} imageId={q.image.id} number={q.number} /> : null}
        <AnswerInput key={q.exam_question_id} q={q} value={values[q.exam_question_id] ?? null} onChange={change} disabled={closed} />
      </Card>
    </Screen>
  );
}

/** The picture comes through a short-lived signed link from the API, never a public address. */
function QuestionImage({ imageId, number }: { imageId: string; number: number }) {
  const { t, num } = useT();
  const th = useTheme();
  const { session, tenantId } = useSignedIn();
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    void must(
      session.api.POST("/api/v1/tenants/{tenant_id}/question-images/{image_id}/link", { params: { path: { tenant_id: tenantId, image_id: imageId } } }),
    )
      .then((l) => setUrl(l.url))
      .catch(() => setFailed(true));
  }, [session, tenantId, imageId]);
  if (failed) return <Text size="caption" tone="danger">{t("تصویر سؤال باز نشد.", "The question picture did not load.")}</Text>;
  if (!url) return <Text size="caption" muted>{t("در حال بارگذاری تصویر…", "Loading picture…")}</Text>;
  return (
    <Image
      source={{ uri: url }}
      accessibilityLabel={t(`تصویر سؤال ${num(number)}`, `Picture for question ${number}`)}
      resizeMode="contain"
      style={{ width: "100%", height: 240, borderRadius: th.radius.md, backgroundColor: th.c.surfaceMuted }}
    />
  );
}
