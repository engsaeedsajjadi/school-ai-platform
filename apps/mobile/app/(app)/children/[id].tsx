import { must, type Session } from "@school/api-client";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { liveStatusLabel, workStatusLabel } from "@/src/labels";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Badge, Banner, Button, Card, Empty, errorText, Field, Resource, Row, Screen, Section, Text } from "@/src/ui";

const TABS = [
  ["overview", "خلاصه", "Overview"],
  ["grades", "نمره‌ها", "Grades"],
  ["attendance", "حضور", "Attendance"],
  ["assignments", "تکالیف", "Assignments"],
  ["exams", "آزمون‌ها", "Exams"],
  ["live", "کلاس زنده", "Live"],
  ["learning", "یادگیری", "Learning"],
  ["contact", "پیام به معلم", "Message"],
] as const;
type Tab = (typeof TABS)[number][0];

const child = (tenant: string, student: string) => ({ params: { path: { tenant_id: tenant, student_user_id: student } } });

export default function ChildPage() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t } = useT();
  const th = useTheme();
  const [tab, setTab] = useState<Tab>("overview");
  const overview = useTenantData(`child:${id}:overview`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/overview", child(tn, id))), [id]);
  const name = overview.state.status === "ready" ? overview.state.data.display_name : "";
  return (
    <>
      <Stack.Screen options={{ title: name || t("فرزند", "Child") }} />
      <View style={{ backgroundColor: th.c.bg }}>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: th.space.xs, padding: th.space.md }} accessibilityRole="tablist">
          {TABS.map(([v, fa, en]) => (
            <Button key={v} label={t(fa, en)} variant={tab === v ? "primary" : "secondary"} onPress={() => setTab(v)} />
          ))}
        </View>
      </View>
      {tab === "overview" ? <Overview id={id} data={overview} /> : null}
      {tab === "grades" ? <Grades id={id} /> : null}
      {tab === "attendance" ? <Attendance id={id} /> : null}
      {tab === "assignments" ? <Assignments id={id} /> : null}
      {tab === "exams" ? <Exams id={id} /> : null}
      {tab === "live" ? <Live id={id} /> : null}
      {tab === "learning" ? <Learning id={id} /> : null}
      {tab === "contact" ? <Contact id={id} /> : null}
    </>
  );
}

function Overview({ id, data }: { id: string; data: ReturnType<typeof useTenantData<import("@school/api-client").Schemas["ChildOverview"]>> }) {
  const { t, num, relative } = useT();
  const alerts = useTenantData(`child:${id}:alerts`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/alerts", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => { void data.reload(); void alerts.reload(); }}>
      <Resource state={data.state} reload={() => void data.reload()}>
        {(o) => (
          <>
            <Card>
              <Text muted size="caption">{o.classroom_names.join("، ")}</Text>
              <Text>{t("میانگین نمره‌های ثبت‌شده: ", "Average of recorded scores: ")}{o.average_percent !== null ? `${num(o.average_percent)}٪` : "—"}</Text>
              <Text muted size="caption">{t("این میانگین کارنامه رسمی نیست.", "This average is not an official grade.")}</Text>
            </Card>
            <Row title={t("تکالیف باز", "Open assignments")} trailing={<Badge label={num(o.assignments_open)} />} />
            <Row title={t("تکالیف تحویل‌نشده", "Missing assignments")} trailing={<Badge label={num(o.assignments_missing)} tone={o.assignments_missing ? "danger" : "neutral"} />} />
            <Row title={t("آزمون‌های پیش رو", "Upcoming exams")} trailing={<Badge label={num(o.exams_upcoming)} />} />
            <Row title={t("غیبت و تأخیر در ۳۰ روز", "Absences and lates, 30 days")} subtitle={`${num(o.absences_30d)} ${t("غیبت", "absent")} · ${num(o.lates_30d)} ${t("تأخیر", "late")}`} />
            {o.next_live_at ? <Row title={t("کلاس زنده بعدی", "Next live class")} subtitle={relative(o.next_live_at)} /> : null}
          </>
        )}
      </Resource>
      <Section title={t("هشدارهای آموزشی", "Learning alerts")}>
        <Resource state={alerts.state} reload={() => void alerts.reload()}>
          {(rows) => (rows.length ? rows.map((a) => <Row key={a.id} title={a.title} subtitle={a.body} />) : <Empty text={t("هشداری نیست.", "No alerts.")} />)}
        </Resource>
      </Section>
    </Screen>
  );
}

function Grades({ id }: { id: string }) {
  const { t, num, date } = useT();
  const card = useTenantData(`child:${id}:report`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/report-card", child(tn, id))), [id]);
  const grades = useTenantData(`child:${id}:grades`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/grades", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => { void card.reload(); void grades.reload(); }}>
      <Section title={t("کارنامه", "Report card")}>
        <Resource state={card.state} reload={() => void card.reload()}>
          {(c) => (
            <>
              {!c.official ? <Banner text={t("این کارنامه هنوز رسمی نشده است.", "This report card is not official yet.")} /> : null}
              {c.rows.map((r) => <Row key={r.subject_name} title={r.subject_name} subtitle={`${num(r.items)} ${t("مورد", "items")}`} trailing={<Badge label={`${num(r.average_percent)}٪`} />} />)}
              {c.overall_percent !== null ? <Text bold>{t("کل: ", "Overall: ")}{num(c.overall_percent)}٪</Text> : null}
            </>
          )}
        </Resource>
      </Section>
      <Section title={t("نمره‌های اخیر", "Recent scores")}>
        <Resource state={grades.state} reload={() => void grades.reload()}>
          {(rows) =>
            rows.length ? rows.map((g, i) => <Row key={`${g.title}-${i}`} title={g.title} subtitle={`${g.subject_name} · ${date(g.graded_at)}`} trailing={<Badge label={`${num(g.score)}/${num(g.max_score)}`} />} />) : <Empty text={t("نمره‌ای ثبت نشده است.", "No scores yet.")} />
          }
        </Resource>
      </Section>
    </Screen>
  );
}

const ATTENDANCE: Record<string, [string, string]> = { present: ["حاضر", "Present"], absent: ["غایب", "Absent"], late: ["تأخیر", "Late"], excused: ["موجه", "Excused"] };

function Attendance({ id }: { id: string }) {
  const { t, num, date } = useT();
  const { state, reload } = useTenantData(`child:${id}:attendance`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/attendance", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => void reload()}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? (
            rows.map((r, i) => (
              <Row
                key={`${r.on_date}-${i}`}
                title={`${date(r.on_date)} · ${r.subject_name}`}
                trailing={<Badge label={`${ATTENDANCE[r.status] ? t(...ATTENDANCE[r.status]!) : r.status}${r.late_minutes ? ` ${num(r.late_minutes)}′` : ""}`} tone={r.status === "absent" ? "danger" : "neutral"} />}
              />
            ))
          ) : (
            <Empty text={t("غیبت یا تأخیری ثبت نشده است.", "No absences or lates recorded.")} />
          )
        }
      </Resource>
    </Screen>
  );
}

function Assignments({ id }: { id: string }) {
  const { t, relative } = useT();
  const { state, reload } = useTenantData(`child:${id}:assignments`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/assignments", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => void reload()}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? rows.map((a) => <Row key={a.id} title={a.title} subtitle={`${a.subject_name} · ${relative(a.due_at)}`} trailing={<Badge label={workStatusLabel(a.work_status, t)} />} />) : <Empty text={t("تکلیفی نیست.", "No assignments.")} />
        }
      </Resource>
    </Screen>
  );
}

function Exams({ id }: { id: string }) {
  const { t, num, relative } = useT();
  const { state, reload } = useTenantData(`child:${id}:exams`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/exams", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => void reload()}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? rows.map((e) => <Row key={e.id} title={e.title} subtitle={`${e.subject_name} · ${relative(e.opens_at)}`} trailing={e.score !== null ? <Badge label={`${num(e.score)}/${num(e.max_score)}`} /> : undefined} />) : <Empty text={t("آزمونی نیست.", "No exams.")} />
        }
      </Resource>
    </Screen>
  );
}

function Live({ id }: { id: string }) {
  const { t, num, dateTime } = useT();
  const { state, reload } = useTenantData(`child:${id}:live`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/live-sessions", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => void reload()}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? (
            rows.map((l) => (
              <Row
                key={l.id}
                title={l.title}
                subtitle={`${l.subject_name} · ${dateTime(l.scheduled_start_at)}${l.attended_seconds !== null ? ` · ${t("حضور", "attended")} ${num(Math.round(l.attended_seconds / 60))} ${t("دقیقه", "min")}` : ""}`}
                trailing={<Badge label={liveStatusLabel(l.status, t)} />}
              />
            ))
          ) : (
            <Empty text={t("کلاس زنده‌ای نیست.", "No live classes.")} />
          )
        }
      </Resource>
    </Screen>
  );
}

const TREND: Record<string, [string, string]> = {
  improving: ["رو به بهبود", "Improving"],
  steady: ["پایدار", "Steady"],
  declining: ["کمی افت کرده", "A little lower lately"],
  unknown: ["هنوز کار کافی برای قضاوت نیست", "Not enough work yet to tell"],
};
const SUGGESTION: Record<string, [string, string]> = {
  review_due: ["چند سرفصل آماده مرور است؛ ده دقیقه مرور در خانه کمک می‌کند.", "A few units are ready for review; ten minutes at home helps."],
  practice: ["تمرین بیشتر در سرفصل‌های «نیازمند تمرین» مفید است.", "More practice on the units marked for practice will help."],
  teacher_suggestion: ["معلم برای فرزندتان تمرینی پیشنهاد کرده است.", "The teacher has suggested some practice for your child."],
  attendance: ["حضور منظم در کلاس به پیشرفت کمک می‌کند.", "Coming to class regularly helps progress."],
  talk_to_teacher: ["معلم پیشنهاد می‌کند درباره پیشرفت فرزندتان گفتگو کنید.", "The teacher suggests a conversation about your child's progress."],
};

function Learning({ id }: { id: string }) {
  const { t } = useT();
  const { state, reload } = useTenantData(`child:${id}:learning`, (s, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/learning", child(tn, id))), [id]);
  return (
    <Screen onRefresh={() => void reload()}>
      <Text muted>{t("این گزارش از کارهای ثبت‌شده فرزندتان ساخته می‌شود؛ نمره یا برچسب نیست.", "This comes from your child's recorded work; it is not a score or a label.")}</Text>
      <Resource state={state} reload={() => void reload()}>
        {(list) =>
          list.length ? (
            list.map((c, i) => (
              <Card key={i}>
                <Text>
                  {t("روند اخیر: ", "Lately: ")}
                  <Text bold>{TREND[c.trend] ? t(...TREND[c.trend]!) : c.trend}</Text>
                </Text>
                {c.strengths.length ? <Text>{t("نقاط قوت: ", "Going well: ") + c.strengths.join(t("، ", ", "))}</Text> : null}
                {c.focus.length ? <Text>{t("نیازمند تمرین: ", "Needs practice: ") + c.focus.join(t("، ", ", "))}</Text> : null}
                {c.suggestions.map((s) => (
                  <Text key={s}>• {SUGGESTION[s] ? t(...SUGGESTION[s]!) : s}</Text>
                ))}
              </Card>
            ))
          ) : (
            <Empty text={t("هنوز کار کافی ثبت نشده است.", "Not enough recorded work yet.")} />
          )
        }
      </Resource>
    </Screen>
  );
}

function Contact({ id }: { id: string }) {
  const { t } = useT();
  const router = useRouter();
  const { session, tenantId } = useSignedIn();
  const teachers = useTenantData(`child:${id}:teachers`, (s: Session, tn) => must(s.api.GET("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/teachers", child(tn, id))), [id]);
  const [teacher, setTeacher] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const c = await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/my-children/{student_user_id}/conversations", { ...child(tenantId, id), body: { subject: subject.trim(), body: body.trim(), teacher_user_id: teacher } }),
      );
      router.push(`/messages/${c.id}`);
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Screen>
      <Text muted>{t("پیام شما به معلم انتخاب‌شده یا دفتر مدرسه می‌رسد.", "Your message goes to the teacher you pick, or to the school office.")}</Text>
      <Resource state={teachers.state} reload={() => void teachers.reload()}>
        {(rows) => (
          <>
            <Button label={t("دفتر مدرسه", "School office")} variant={teacher === null ? "primary" : "secondary"} onPress={() => setTeacher(null)} />
            {rows.map((r) => (
              <Button key={`${r.teacher_user_id}-${r.subject_name}`} label={`${r.display_name}${r.subject_name ? ` · ${r.subject_name}` : ""}`} variant={teacher === r.teacher_user_id ? "primary" : "secondary"} onPress={() => setTeacher(r.teacher_user_id)} />
            ))}
          </>
        )}
      </Resource>
      <Field label={t("موضوع", "Subject")} value={subject} onChangeText={setSubject} maxLength={200} />
      <Field label={t("متن پیام", "Message")} value={body} onChangeText={setBody} multiline maxLength={4000} />
      {error ? <Banner tone="danger" text={error} /> : null}
      <Button label={t("ارسال", "Send")} busy={busy} disabled={!subject.trim() || !body.trim()} onPress={() => void start()} />
    </Screen>
  );
}
