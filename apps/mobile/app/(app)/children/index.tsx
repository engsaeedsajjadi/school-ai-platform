import { useRouter } from "expo-router";

import { myChildren, useTenantData } from "@/src/data";
import { useT } from "@/src/i18n";
import { Empty, Resource, Row, Screen } from "@/src/ui";

export default function Children() {
  const { t } = useT();
  const router = useRouter();
  const { state, reload } = useTenantData("children", myChildren);
  return (
    <Screen onRefresh={() => void reload()} refreshing={state.status === "ready" && state.refreshing}>
      <Resource state={state} reload={() => void reload()}>
        {(rows) =>
          rows.length ? (
            rows.map((c) => (
              <Row key={c.student_user_id} testID={`child-${c.student_user_id}`} title={c.display_name} subtitle={c.relationship} onPress={() => router.push(`/children/${c.student_user_id}`)} />
            ))
          ) : (
            <Empty text={t("هنوز فرزندی به حساب شما وصل و تأیید نشده است. مدرسه ارتباط را تأیید می‌کند.", "No child is linked and confirmed on your account yet. The school confirms the link.")} />
          )
        }
      </Resource>
    </Screen>
  );
}
