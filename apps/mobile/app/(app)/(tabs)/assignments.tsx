import { useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { myAssignments, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { workStatusLabel } from "@/src/labels";
import { Badge, Button, Empty, Resource, Row, Screen } from "@/src/ui";


export default function Assignments() {
  const { t, relative } = useT();
  const router = useRouter();
  const [show, setShow] = useState<"open" | "done">("open");
  const { state, reload } = useTenantData("assignments", myAssignments);
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <View style={{ flexDirection: "row", gap: 8 }} accessibilityRole="tablist">
        <View style={{ flex: 1 }}>
          <Button label={t("باز", "Open")} variant={show === "open" ? "primary" : "secondary"} onPress={() => setShow("open")} />
        </View>
        <View style={{ flex: 1 }}>
          <Button label={t("انجام‌شده", "Done")} variant={show === "done" ? "primary" : "secondary"} onPress={() => setShow("done")} />
        </View>
      </View>
      <Resource state={state} reload={() => void reload()}>
        {(rows) => {
          const list = rows
            .filter((a) => (show === "open" ? a.work_status === "not_submitted" || a.work_status === "returned" : a.work_status === "submitted" || a.work_status === "graded"))
            .sort((a, b) => (show === "open" ? a.due_at.localeCompare(b.due_at) : b.due_at.localeCompare(a.due_at)));
          if (!list.length) return <Empty text={show === "open" ? t("تکلیف بازی ندارید.", "No open assignments.") : t("هنوز چیزی تحویل نداده‌اید.", "Nothing handed in yet.")} />;
          return list.map((a) => (
            <Row
              key={a.id}
              testID={`assignment-${a.id}`}
              title={a.title}
              subtitle={`${a.subject_name} · ${t("مهلت", "Due")} ${relative(a.due_at)}`}
              trailing={<Badge label={a.late && a.work_status === "not_submitted" ? t("دیر", "Late") : workStatusLabel(a.work_status, t)} tone={a.late ? "danger" : a.work_status === "graded" ? "success" : "neutral"} />}
              onPress={() => router.push(`/assignment/${a.id}`)}
            />
          ));
        }}
      </Resource>
    </Screen>
  );
}
