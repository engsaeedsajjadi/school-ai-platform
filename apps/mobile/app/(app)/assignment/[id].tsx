import { must } from "@school/api-client";
import * as Crypto from "expo-crypto";
import * as DocumentPicker from "expo-document-picker";
import { Stack, useLocalSearchParams } from "expo-router";
import { useRef, useState } from "react";
import { Linking, View } from "react-native";

import { tenantPath, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { workStatusLabel } from "@/src/labels";
import { useSignedIn } from "@/src/session";
import { Badge, Banner, Button, Card, errorText, Field, Resource, Row, Screen, Section, Text } from "@/src/ui";

type Picked = { uri: string; name: string; mimeType?: string | null; size?: number | null };
const MAX_FILES = 5;

export default function AssignmentDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, num, dateTime } = useT();
  const { session, tenantId } = useSignedIn();
  const { state, reload } = useTenantData(`assignment:${id}`, (s, tid) =>
    must(s.api.GET("/api/v1/tenants/{tenant_id}/my-assignments/{assignment_id}", { params: { path: { tenant_id: tid, assignment_id: id } } })),
  [id]);
  const [body, setBody] = useState("");
  const [files, setFiles] = useState<Picked[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "neutral" | "danger"; text: string } | null>(null);
  // One id per hand-in, kept across retries, so a send that timed out but arrived is not doubled.
  const opId = useRef<string>(Crypto.randomUUID());

  const pick = async () => {
    const r = await DocumentPicker.getDocumentAsync({ multiple: true, copyToCacheDirectory: true });
    if (r.canceled) return;
    setFiles((f) => [...f, ...r.assets.map((a) => ({ uri: a.uri, name: a.name, mimeType: a.mimeType, size: a.size }))].slice(0, MAX_FILES));
  };

  const submit = async () => {
    setBusy(true);
    setMsg(null);
    const form = new FormData();
    form.append("client_op_id", opId.current);
    if (body.trim()) form.append("body", body.trim());
    for (const f of files) form.append("files", { uri: f.uri, name: f.name, type: f.mimeType ?? "application/octet-stream" } as unknown as Blob);
    try {
      await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/my-assignments/{assignment_id}/submissions", {
          params: { path: { tenant_id: tenantId, assignment_id: id } },
          body: {} as never,
          bodySerializer: () => form,
        }),
      );
      opId.current = Crypto.randomUUID();
      setBody("");
      setFiles([]);
      setMsg({ tone: "neutral", text: t("تکلیف تحویل شد.", "Handed in.") });
      void reload();
    } catch (e) {
      setMsg({ tone: "danger", text: errorText(e, t) });
    } finally {
      setBusy(false);
    }
  };

  const openFile = async (fileId: string, kind: "attachment" | "submission") => {
    try {
      const link = await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/assignment-files/{file_id}/link", { params: { path: { ...tenantPath(tenantId).params.path, file_id: fileId } }, body: { kind } }),
      );
      await Linking.openURL(link.url);
    } catch (e) {
      setMsg({ tone: "danger", text: errorText(e, t) });
    }
  };

  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(a) => (
          <>
            <Stack.Screen options={{ title: a.title }} />
            <Card>
              <Text size="title">{a.title}</Text>
              <Text muted>{`${a.subject_name} · ${a.teacher_name}`}</Text>
              <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
                <Badge label={workStatusLabel(a.work_status, t)} tone={a.work_status === "graded" ? "success" : "neutral"} />
                {a.late ? <Badge label={t("دیر", "Late")} tone="danger" /> : null}
              </View>
              <Text size="caption" muted>{`${t("مهلت", "Due")}: ${dateTime(a.due_at)}`}</Text>
              {a.score !== null ? <Text bold>{t(`نمره: ${num(a.score)} از ${num(a.max_score)}`, `Score: ${a.score} of ${a.max_score}`)}</Text> : null}
              {a.instructions ? <Text>{a.instructions}</Text> : null}
            </Card>
            {a.attachments.length ? (
              <Section title={t("پیوست‌های معلم", "Teacher's files")}>
                {a.attachments.map((f) => (
                  <Row key={f.id} title={f.file_name} onPress={() => void openFile(f.id, "attachment")} />
                ))}
              </Section>
            ) : null}
            {a.submission?.versions.length ? (
              <Section title={t("کارهای تحویل‌شده شما", "What you handed in")}>
                {[...a.submission.versions].reverse().map((v) => (
                  <Card key={v.id}>
                    <Text size="caption" muted>{`${t("نسخه", "Version")} ${num(v.version)} · ${dateTime(v.created_at)}${v.late ? t(" · دیر", " · late") : ""}`}</Text>
                    {v.body ? <Text>{v.body}</Text> : null}
                    {v.files.map((f) => (
                      <Row key={f.id} title={f.file_name} onPress={() => void openFile(f.id, "submission")} />
                    ))}
                  </Card>
                ))}
              </Section>
            ) : null}
            {a.submission?.returned_note ? <Banner text={`${t("یادداشت معلم", "Teacher's note")}: ${a.submission.returned_note}`} /> : null}
            {a.can_submit ? (
              <Section title={a.submission ? t("تحویل دوباره", "Hand in again") : t("تحویل", "Hand in")}>
                <Card>
                  <Field label={t("پاسخ", "Your answer")} value={body} onChangeText={setBody} multiline maxLength={50000} style={{ minHeight: 120, textAlignVertical: "top" }} />
                  {files.map((f, i) => (
                    <Row key={`${f.uri}-${i}`} title={f.name} trailing={<Button label={t("حذف", "Remove")} variant="secondary" onPress={() => setFiles((x) => x.filter((_, k) => k !== i))} />} />
                  ))}
                  {files.length < MAX_FILES ? <Button label={t("افزودن فایل", "Add a file")} variant="secondary" onPress={() => void pick()} /> : null}
                  {msg ? <Banner tone={msg.tone} text={msg.text} /> : null}
                  <Button label={t("تحویل تکلیف", "Hand in")} busy={busy} disabled={!body.trim() && !files.length} onPress={() => void submit()} />
                </Card>
              </Section>
            ) : msg ? (
              <Banner tone={msg.tone} text={msg.text} />
            ) : null}
          </>
        )}
      </Resource>
    </Screen>
  );
}
