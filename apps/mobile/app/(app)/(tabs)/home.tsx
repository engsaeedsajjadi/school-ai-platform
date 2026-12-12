import { useRouter } from "expo-router";
import { View } from "react-native";

import { myAssignments, myChildren, myClasses, myExams, myLive, myTimetable, unreadCount, useTenantData } from "@/src/data";
import { schoolWeekday, useT } from "@/src/i18n";
import { audienceOf, teaches } from "@/src/roles";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Badge, Card, Empty, Resource, Row, Screen, Section, Text } from "@/src/ui";

export default function Home() {
  const { t, num, time, relative } = useT();
  const th = useTheme();
  const router = useRouter();
  const { user, role, membership } = useSignedIn();
  const who = audienceOf(role);

  const unread = useTenantData("unread", unreadCount);
  const today = useTenantData("timetable", async (s, tid) => (who === "guardian" ? [] : myTimetable(s, tid)), [who]);
  const work = useTenantData(
    "home-work",
    async (s, tid) =>
      who === "student" ? { assignments: await myAssignments(s, tid), exams: await myExams(s, tid) } : { assignments: [], exams: [] },
    [who],
  );
  const live = useTenantData("live", async (s, tid) => (who === "guardian" ? [] : myLive(s, tid)), [who]);
  const classes = useTenantData("classes", async (s, tid) => (teaches(who) ? myClasses(s, tid) : []), [who]);
  const children = useTenantData("children", async (s, tid) => (who === "guardian" ? myChildren(s, tid) : []), [who]);

  const refreshing = [unread, today, work, live, classes, children].some((r) => r.state.status === "ready" && r.state.refreshing);
  const reloadAll = () => [unread, today, work, live, classes, children].forEach((r) => void r.reload());
  const weekday = schoolWeekday(new Date());

  return (
    <Screen onRefresh={reloadAll} refreshing={refreshing}>
      <View style={{ gap: th.space.xs }}>
        <Text size="heading" accessibilityRole="header">
          {t(`سلام ${user.display_name}`, `Hello ${user.display_name}`)}
        </Text>
        {membership ? <Text muted>{membership.tenant_name}</Text> : null}
      </View>

      {unread.state.status === "ready" && unread.state.data.count > 0 ? (
        <Row
          title={t(`${num(unread.state.data.count)} اعلان خوانده‌نشده`, `${unread.state.data.count} unread notifications`)}
          onPress={() => router.push("/inbox")}
        />
      ) : null}

      {who !== "guardian" ? (
        <Section title={t("امروز", "Today")}>
          <Resource state={today.state} reload={today.reload}>
            {(rows) => {
              const mine = rows.filter((r) => r.weekday === weekday).sort((a, b) => a.starts_at.localeCompare(b.starts_at));
              return mine.length ? (
                mine.map((r) => (
                  <Row
                    key={r.id}
                    title={r.subject_name ?? r.classroom_name}
                    subtitle={`${num(r.starts_at.slice(0, 5))}–${num(r.ends_at.slice(0, 5))} · ${r.classroom_name}${r.room ? ` · ${r.room}` : ""}`}
                  />
                ))
              ) : (
                <Empty text={t("امروز کلاسی ندارید.", "No classes today.")} />
              );
            }}
          </Resource>
        </Section>
      ) : null}

      {who === "student" ? (
        <Section title={t("کارهای پیش رو", "Coming up")}>
          <Resource state={work.state} reload={work.reload}>
            {({ assignments, exams }) => {
              const open = assignments.filter((a) => a.can_submit).slice(0, 3);
              const soon = exams.filter((e) => e.state === "open" || e.state === "upcoming").slice(0, 3);
              if (!open.length && !soon.length) return <Empty text={t("کار باز ندارید.", "Nothing due.")} />;
              return (
                <>
                  {soon.map((e) => (
                    <Row
                      key={e.id}
                      title={e.title}
                      subtitle={`${e.subject_name} · ${e.state === "open" ? t("باز است", "Open now") : relative(e.opens_at)}`}
                      trailing={e.state === "open" ? <Badge tone="primary" label={t("آزمون", "Exam")} /> : undefined}
                      onPress={() => router.push(`/exam/${e.id}`)}
                    />
                  ))}
                  {open.map((a) => (
                    <Row
                      key={a.id}
                      title={a.title}
                      subtitle={`${a.subject_name} · ${t("مهلت", "Due")} ${relative(a.due_at)}`}
                      trailing={a.late ? <Badge tone="danger" label={t("دیر", "Late")} /> : undefined}
                      onPress={() => router.push(`/assignment/${a.id}`)}
                    />
                  ))}
                </>
              );
            }}
          </Resource>
        </Section>
      ) : null}

      {who !== "guardian" ? (
        <Resource state={live.state} reload={live.reload}>
          {(rows) => {
            const next = rows.filter((r) => r.status === "live" || r.status === "scheduled").slice(0, 2);
            return next.length ? (
              <Section title={t("کلاس زنده", "Live classes")}>
                {next.map((r) => (
                  <Row
                    key={r.id}
                    title={r.title}
                    subtitle={r.status === "live" ? t("در حال برگزاری", "Happening now") : `${relative(r.scheduled_start_at)} · ${time(r.scheduled_start_at)}`}
                    trailing={r.status === "live" ? <Badge tone="danger" label={t("زنده", "Live")} /> : undefined}
                    onPress={() => router.push(`/live/${r.id}`)}
                  />
                ))}
              </Section>
            ) : null;
          }}
        </Resource>
      ) : null}

      {teaches(who) ? (
        <Section title={t("کلاس‌های من", "My classes")}>
          <Resource state={classes.state} reload={classes.reload}>
            {(rows) =>
              rows.length ? (
                rows.map((c) => <Row key={`${c.classroom_id}-${c.subject_id ?? ""}`} title={c.classroom_name} subtitle={c.subject_name ?? c.academic_year_name} />)
              ) : (
                <Empty text={t("کلاسی به شما داده نشده است.", "No classes assigned to you.")} />
              )
            }
          </Resource>
          <Row title={t("بانک سؤال", "Question banks")} onPress={() => router.push("/bank")} />
        </Section>
      ) : null}

      {who === "guardian" ? (
        <Section title={t("فرزندان", "Children")}>
          <Resource state={children.state} reload={children.reload}>
            {(rows) =>
              rows.length ? (
                rows.map((c) => <Row key={c.student_user_id} title={c.display_name} onPress={() => router.push(`/children/${c.student_user_id}`)} />)
              ) : (
                <Card>
                  <Text muted>{t("هنوز فرزندی به حساب شما وصل نشده است. از بخش بیشتر درخواست اتصال بفرستید.", "No child is linked yet. Send a link request from More.")}</Text>
                </Card>
              )
            }
          </Resource>
        </Section>
      ) : null}
    </Screen>
  );
}
