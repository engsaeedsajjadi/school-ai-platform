import { must } from "@school/api-client";
import { useState } from "react";
import { View } from "react-native";

import { myLearning, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { recKindLabel, recReasonLabel, unitStatusLabel } from "@/src/labels";
import { useSignedIn } from "@/src/session";
import { useTheme } from "@/src/theme";
import { Badge, Banner, Button, Card, Empty, errorText, Resource, Screen, Section, Text } from "@/src/ui";

const RATINGS: ["again" | "hard" | "good" | "easy", string, string][] = [
  ["again", "یادم نبود", "Forgot"],
  ["hard", "سخت", "Hard"],
  ["good", "خوب", "Good"],
  ["easy", "آسان", "Easy"],
];

function Mastery({ value }: { value: number | null }) {
  const th = useTheme();
  const { t, num } = useT();
  const pct = value === null ? null : Math.round(value * 100);
  return (
    <View accessibilityRole="progressbar" accessibilityValue={pct === null ? undefined : { min: 0, max: 100, now: pct }} accessibilityLabel={t("میزان تسلط", "Mastery")} style={{ gap: 4 }}>
      <View style={{ height: 8, borderRadius: 4, backgroundColor: th.c.surfaceMuted, overflow: "hidden" }}>
        <View style={{ width: `${pct ?? 0}%`, height: 8, backgroundColor: th.c.primary }} />
      </View>
      <Text size="caption" muted>
        {pct === null ? t("هنوز داده کافی نیست", "Not enough evidence yet") : t(`${num(pct)}٪ تسلط`, `${pct}% mastery`)}
      </Text>
    </View>
  );
}

export default function Learning() {
  const { t, relative } = useT();
  const { session, tenantId } = useSignedIn();
  const { state, reload } = useTenantData("learning", myLearning);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const rate = async (reviewId: string, rating: (typeof RATINGS)[number][0]) => {
    setBusy(reviewId);
    setError(null);
    try {
      await must(
        session.api.POST("/api/v1/tenants/{tenant_id}/my-learning/reviews/{review_id}", { params: { path: { tenant_id: tenantId, review_id: reviewId } }, body: { rating } }),
      );
      void reload();
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      {error ? <Banner tone="danger" text={error} /> : null}
      <Resource state={state} reload={() => void reload()}>
        {(schools) =>
          schools.length ? (
            schools.map((l) => (
              <View key={l.school_id} style={{ gap: 16 }}>
                <Section title={t("مرورهای امروز", "Reviews due")}>
                  {l.reviews_due.length ? (
                    l.reviews_due.map((r) => (
                      <Card key={r.id}>
                        <Text bold>{r.unit_title}</Text>
                        <Text size="caption" muted>
                          {r.course_title}
                        </Text>
                        <Text size="caption">{t("چقدر به یادتان مانده بود؟", "How well did you remember it?")}</Text>
                        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                          {RATINGS.map(([v, fa, en]) => (
                            <View key={v} style={{ flexGrow: 1 }}>
                              <Button label={t(fa, en)} variant="secondary" busy={busy === r.id} onPress={() => void rate(r.id, v)} />
                            </View>
                          ))}
                        </View>
                      </Card>
                    ))
                  ) : (
                    <Empty text={t("امروز مروری ندارید.", "Nothing to review today.")} />
                  )}
                  {l.reviews_upcoming.slice(0, 3).map((r) => (
                    <Text key={r.id} size="caption" muted>{`${r.unit_title} · ${relative(r.due_at)}`}</Text>
                  ))}
                </Section>
                {l.recommendations.length ? (
                  <Section title={t("پیشنهاد برای شما", "Suggested for you")}>
                    {l.recommendations.map((r) => (
                      <Card key={r.id}>
                        <Badge label={recKindLabel(r.kind, t)} tone={r.by_teacher ? "primary" : "neutral"} />
                        <Text bold>{r.unit_title}</Text>
                        <Text size="caption" muted>
                          {r.kind === "prerequisite" && r.prerequisite_unit_title
                            ? t(`پیش‌نیاز: ${r.prerequisite_unit_title}`, `Prerequisite: ${r.prerequisite_unit_title}`)
                            : recReasonLabel(r.reason_code, t)}
                        </Text>
                        {r.note ? <Text>{r.note}</Text> : null}
                      </Card>
                    ))}
                  </Section>
                ) : null}
                {l.courses.map((c) => (
                  <Section key={c.course_id} title={`${c.title} · ${c.subject_name}`}>
                    {c.units.map((u) => (
                      <Card key={u.unit_id}>
                        <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
                          <Text bold style={{ flex: 1 }}>
                            {u.title}
                          </Text>
                          <Badge label={unitStatusLabel(u.status, t)} tone={u.status === "mastered" ? "success" : "neutral"} />
                        </View>
                        <Mastery value={u.mastery} />
                      </Card>
                    ))}
                  </Section>
                ))}
              </View>
            ))
          ) : (
            <Empty text={t("هنوز درسی با مسیر یادگیری برای شما نیست.", "No course with a learning path for you yet.")} />
          )
        }
      </Resource>
    </Screen>
  );
}
