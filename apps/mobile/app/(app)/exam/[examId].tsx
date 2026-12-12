import { must } from "@school/api-client";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Alert } from "react-native";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { examStateLabel } from "@/src/labels";
import { useSignedIn } from "@/src/session";
import { Badge, Banner, Button, Card, errorText, Resource, Row, Screen, Section, Text } from "@/src/ui";

export default function ExamDetail() {
  const { examId } = useLocalSearchParams<{ examId: string }>();
  const { t, num, dateTime } = useT();
  const router = useRouter();
  const { session, tenantId } = useSignedIn();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { state, reload } = useTenantData(
    `exam:${examId}`,
    (s, tid) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}", { params: { path: { tenant_id: tid, exam_id: examId } } })),
    [examId],
  );

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const a = await must(session.api.POST("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts", { params: { path: { tenant_id: tenantId, exam_id: examId } } }));
      router.replace(`/attempt/${examId}/${a.id}`);
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  const confirmStart = (minutes: number) =>
    Alert.alert(t("شروع آزمون", "Start the exam"), t(`زمان شما ${num(minutes)} دقیقه است و با شروع، شمارش آغاز می‌شود.`, `You have ${minutes} minutes, counted from the start.`), [
      { text: t("انصراف", "Cancel"), style: "cancel" },
      { text: t("شروع", "Start"), onPress: () => void start() },
    ]);

  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(e) => (
          <>
            <Stack.Screen options={{ title: e.title }} />
            <Card>
              <Text size="title">{e.title}</Text>
              <Text muted>{`${e.subject_name} · ${e.teacher_name}`}</Text>
              <Badge label={examStateLabel(e.state, t)} tone={e.state === "open" ? "primary" : "neutral"} />
              <Text size="caption">{`${t("باز از", "Opens")} ${dateTime(e.opens_at)}`}</Text>
              <Text size="caption">{`${t("بسته در", "Closes")} ${dateTime(e.closes_at)}`}</Text>
              <Text size="caption">
                {t(`${num(e.question_count)} سؤال · ${num(e.duration_minutes)} دقیقه · تلاش ${num(e.attempts_used)} از ${num(e.max_attempts)}`, `${e.question_count} questions · ${e.duration_minutes} min · attempt ${e.attempts_used} of ${e.max_attempts}`)}
              </Text>
              {e.instructions ? <Text>{e.instructions}</Text> : null}
              {e.high_stakes ? <Banner text={t("این آزمون مهم است: پیش از شروع، اتصال و شارژ گوشی را بررسی کنید.", "This is a high-stakes exam: check your connection and battery before you start.")} /> : null}
            </Card>
            {error ? <Banner tone="danger" text={error} /> : null}
            {e.open_attempt_id ? (
              <Button label={t("ادامه آزمون", "Resume the exam")} onPress={() => router.replace(`/attempt/${examId}/${e.open_attempt_id}`)} />
            ) : e.can_start ? (
              <Button testID="start" label={t("شروع آزمون", "Start the exam")} busy={busy} onPress={() => confirmStart(e.duration_minutes)} />
            ) : null}
            {e.attempts.length ? (
              <Section title={t("تلاش‌های شما", "Your attempts")}>
                {e.attempts.map((a) => (
                  <Row
                    key={a.id}
                    title={t(`تلاش ${num(a.number)}`, `Attempt ${a.number}`)}
                    subtitle={a.score !== null && e.results_visible ? `${num(a.score)} / ${num(e.max_score)}` : a.status === "in_progress" ? t("در حال انجام", "In progress") : t("ثبت شد", "Submitted")}
                  />
                ))}
              </Section>
            ) : null}
          </>
        )}
      </Resource>
    </Screen>
  );
}
