/**
 * One answer control per question kind (the eight kinds of phase 6b). The response shapes are
 * the ones the server grades: {choice}, {choices}, {value}, {blanks}, {matches}, {text}.
 */
import type { Paper } from "@school/api-client";
import { Pressable, View } from "react-native";

import { useT } from "../i18n";
import { useTheme } from "../theme";
import { Field, Text } from "../ui";

export type Question = Paper["questions"][number];
export type Resp = Record<string, unknown> | null;
type Option = { id: string; text: string };

function Choice({ label, selected, multi, onPress, disabled }: { label: string; selected: boolean; multi: boolean; onPress: () => void; disabled: boolean }) {
  const th = useTheme();
  return (
    <Pressable
      accessibilityRole={multi ? "checkbox" : "radio"}
      accessibilityState={{ checked: selected, disabled }}
      accessibilityLabel={label}
      disabled={disabled}
      onPress={onPress}
      style={{
        minHeight: th.touchTarget,
        flexDirection: "row",
        alignItems: "center",
        gap: th.space.md,
        paddingHorizontal: th.space.md,
        borderRadius: th.radius.md,
        borderWidth: selected ? 2 : 1,
        borderColor: selected ? th.c.primary : th.c.border,
        backgroundColor: selected ? th.c.surfaceMuted : th.c.surface,
      }}
    >
      <View
        style={{
          width: 22,
          height: 22,
          borderRadius: multi ? 4 : 11,
          borderWidth: 2,
          borderColor: selected ? th.c.primary : th.c.textMuted,
          backgroundColor: selected ? th.c.primary : "transparent",
        }}
      />
      <Text style={{ flex: 1 }}>{label}</Text>
    </Pressable>
  );
}

export function AnswerInput({ q, value, onChange, disabled = false }: { q: Question; value: Resp; onChange: (r: Resp) => void; disabled?: boolean }) {
  const { t, num } = useT();
  const th = useTheme();
  const opts = Array.isArray(q.data.options) ? (q.data.options as Option[]) : [];
  switch (q.kind) {
    case "single_choice":
    case "image":
      return (
        <View accessibilityRole="radiogroup" style={{ gap: th.space.sm }}>
          {opts.map((o) => (
            <Choice key={o.id} label={o.text} multi={false} disabled={disabled} selected={value?.choice === o.id} onPress={() => onChange({ choice: o.id })} />
          ))}
        </View>
      );
    case "multi_choice": {
      const chosen = Array.isArray(value?.choices) ? (value.choices as string[]) : [];
      return (
        <View style={{ gap: th.space.sm }}>
          <Text size="caption" muted>
            {t("همه گزینه‌های درست را انتخاب کنید.", "Choose every correct option.")}
          </Text>
          {opts.map((o) => {
            const on = chosen.includes(o.id);
            return (
              <Choice
                key={o.id}
                label={o.text}
                multi
                disabled={disabled}
                selected={on}
                onPress={() => {
                  const next = on ? chosen.filter((c) => c !== o.id) : [...chosen, o.id];
                  onChange(next.length ? { choices: next } : null);
                }}
              />
            );
          })}
        </View>
      );
    }
    case "true_false":
      return (
        <View accessibilityRole="radiogroup" style={{ gap: th.space.sm }}>
          <Choice label={t("درست", "True")} multi={false} disabled={disabled} selected={value?.value === true} onPress={() => onChange({ value: true })} />
          <Choice label={t("نادرست", "False")} multi={false} disabled={disabled} selected={value?.value === false} onPress={() => onChange({ value: false })} />
        </View>
      );
    case "fill_blank": {
      const n = typeof q.data.blanks === "number" ? q.data.blanks : 0;
      const blanks = Array.isArray(value?.blanks) ? (value.blanks as string[]) : Array.from({ length: n }, () => "");
      return (
        <View style={{ gap: th.space.sm }}>
          {Array.from({ length: n }, (_, i) => (
            <Field
              key={i}
              label={t(`جای خالی ${num(i + 1)}`, `Blank ${i + 1}`)}
              editable={!disabled}
              value={blanks[i] ?? ""}
              maxLength={200}
              onChangeText={(text) => {
                const next = Array.from({ length: n }, (_, k) => blanks[k] ?? "");
                next[i] = text;
                onChange(next.some((b) => b.trim()) ? { blanks: next } : null);
              }}
            />
          ))}
        </View>
      );
    }
    case "matching": {
      const left = Array.isArray(q.data.left) ? (q.data.left as Option[]) : [];
      const right = Array.isArray(q.data.right) ? (q.data.right as Option[]) : [];
      const matches = (value?.matches ?? {}) as Record<string, string>;
      return (
        <View style={{ gap: th.space.lg }}>
          {left.map((l) => (
            <View key={l.id} style={{ gap: th.space.xs }}>
              <Text bold>{l.text}</Text>
              <View accessibilityRole="radiogroup" accessibilityLabel={l.text} style={{ gap: th.space.xs }}>
                {right.map((r) => (
                  <Choice
                    key={r.id}
                    label={r.text}
                    multi={false}
                    disabled={disabled}
                    selected={matches[l.id] === r.id}
                    onPress={() => {
                      const next = { ...matches };
                      if (next[l.id] === r.id) delete next[l.id];
                      else next[l.id] = r.id;
                      onChange(Object.keys(next).length ? { matches: next } : null);
                    }}
                  />
                ))}
              </View>
            </View>
          ))}
        </View>
      );
    }
    case "short_answer":
      return (
        <Field
          label={t("پاسخ", "Answer")}
          editable={!disabled}
          maxLength={500}
          value={typeof value?.text === "string" ? value.text : ""}
          onChangeText={(text) => onChange(text ? { text } : null)}
        />
      );
    case "essay": {
      const text = typeof value?.text === "string" ? value.text : "";
      const max = typeof q.data.max_words === "number" ? q.data.max_words : null;
      const words = text.trim() ? text.trim().split(/\s+/).length : 0;
      return (
        <View style={{ gap: th.space.xs }}>
          <Field
            label={t("پاسخ تشریحی", "Your answer")}
            editable={!disabled}
            multiline
            maxLength={20000}
            value={text}
            onChangeText={(v) => onChange(v ? { text: v } : null)}
            style={{ minHeight: 160, textAlignVertical: "top" }}
          />
          <Text size="caption" tone={max !== null && words > max ? "danger" : undefined} muted={!(max !== null && words > max)}>
            {max === null ? t(`${num(words)} کلمه`, `${words} words`) : t(`${num(words)} از ${num(max)} کلمه`, `${words} of ${max} words`)}
          </Text>
        </View>
      );
    }
    default:
      return <Text muted>{t("این نوع سؤال در این نسخه از برنامه پشتیبانی نمی‌شود.", "This kind of question is not supported in this version of the app.")}</Text>;
  }
}

/** mm:ss (or h:mm:ss) for the countdown, in the person's digits. */
export function formatRemaining(ms: number, num: (n: string) => string): string {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return num(h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`);
}
