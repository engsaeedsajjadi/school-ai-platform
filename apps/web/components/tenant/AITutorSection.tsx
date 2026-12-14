"use client";

import { useCallback, useState, type FormEvent } from "react";
import { GraduationCap, MessageSquarePlus, Sparkles, UserRound } from "lucide-react";

import { ApiError } from "@/lib/api";
import { ai, TUTOR_MODES, type AIStatus, type Conversation, type ConversationDetail, type Message, type StatusReason, type TutorMode } from "@/lib/ai";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";

import { EmptyState } from "../ds/feedback";
import { Alert, Badge, Button, Card, Select } from "../ui";
import { AIServiceStatus } from "./AIServiceStatus";
import { ImageToText, ListenButton, useMediaStatus, VoiceInput } from "./AIMediaTools";
import { errorText, Loading, useLoad, type Notice } from "./shared";

/** The person's own message sits at the reading end, the tutor's at the start, like a chat. */
const bubbleUser =
  "max-w-[min(100%,40rem)] self-end rounded-[var(--radius-lg)] rounded-se-[var(--radius-sm)] bg-primary-soft p-3 text-sm text-text";
const bubbleAssistant =
  "max-w-[min(100%,46rem)] self-start rounded-[var(--radius-lg)] rounded-ss-[var(--radius-sm)] border border-border bg-surface p-3 text-sm shadow-[var(--shadow-card)]";

const area = "min-h-24 w-full rounded-[var(--radius-md)] border border-border bg-surface px-3 py-2 text-base text-text";

export function modeLabel(m: TutorMode): string {
  switch (m) {
    case "explain":
      return tr("توضیح مفهوم", "Explain");
    case "hint":
      return tr("فقط راهنمایی", "Just a hint");
    case "solve_steps":
      return tr("حل گام‌به‌گام", "Step by step");
    case "check_mistake":
      return tr("پیدا کردن اشتباه", "Find my mistake");
    case "practice":
      return tr("تمرین تازه", "New practice");
  }
}

export function reasonText(r: StatusReason): string {
  switch (r) {
    case "disabled":
      return tr("هوش مصنوعی برای این سازمان خاموش است.", "AI is turned off for this organization.");
    case "not_configured":
      return tr("هنوز مدلی برای دستیار هوشمند روی سرور تنظیم نشده است.", "No AI model is set up on the server yet.");
    case "tutor_disabled":
      return tr("معلم هوشمند برای این سازمان خاموش است.", "The AI tutor is turned off for this organization.");
    case "not_a_learner":
      return tr("معلم هوشمند برای دانش‌آموزانِ ثبت‌نام‌شده در یک کلاس و معلمانی است که کلاسی دارند.", "The AI tutor is for students enrolled in a class and for teachers with a class.");
    case "consent_required":
      return tr(
        "برای استفاده از معلم هوشمند، ولی شما باید در پنل والدین رضایت بدهد.",
        "Your guardian needs to give consent in the parent portal before you use the AI tutor.",
      );
    case "exam_in_progress":
      return tr("تا پایان آزمونی که شروع کرده‌اید، معلم هوشمند بسته است.", "The AI tutor is closed until the exam you started ends.");
  }
}

/**
 * The AI tutor for learners (and teachers trying it): ask with a mode, keep conversations,
 * see which lessons an answer came from, mark answers helpful. The API checks consent, exams,
 * limits and what material the caller may see; the page only shows what it answers.
 */
export function AITutorSection({ tenantId }: { tenantId: string }) {
  const [status] = useLoad<AIStatus>(useCallback(() => ai.status(tenantId), [tenantId]));
  return (
    <Card id="ai-tutor" title={tr("معلم هوشمند", "AI tutor")} icon={<GraduationCap />}>
      <Loading state={status}>
        {(s) => (
          <div className="flex flex-col gap-4">
            <AIServiceStatus status={s} available={s.tutor_available} />
            {s.tutor_available ? (
              <Tutor tenantId={tenantId} streaming={s.streaming === true} />
            ) : (
              <EmptyState
                icon={<GraduationCap />}
                title={tr("معلم هوشمند فعلاً بسته است", "The AI tutor is closed for now")}
                description={s.reason ? reasonText(s.reason) : tr("معلم هوشمند در دسترس نیست.", "The AI tutor isn't available.")}
              />
            )}
          </div>
        )}
      </Loading>
    </Card>
  );
}

function Tutor({ tenantId, streaming }: { tenantId: string; streaming: boolean }) {
  const [list, reloadList] = useLoad<Conversation[]>(useCallback(() => ai.conversations(tenantId), [tenantId]));
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
      <nav aria-label={tr("گفتگوهای من", "My conversations")} className="flex flex-col gap-2">
        <Button variant={open === null ? "primary" : "secondary"} onClick={() => setOpen(null)}>
          <MessageSquarePlus aria-hidden="true" className="size-4" />
          {tr("گفتگوی تازه", "New conversation")}
        </Button>
        <Loading state={list} empty={(d) => d.length === 0}>
          {(rows) => (
            <ul className="flex flex-col gap-1 text-sm">
              {rows.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    aria-current={open === c.id ? "true" : undefined}
                    className="w-full rounded-[var(--radius-md)] border-s-2 border-transparent px-2.5 py-2 text-start transition-colors hover:bg-surface-muted aria-[current=true]:border-primary aria-[current=true]:bg-primary-soft aria-[current=true]:font-bold"
                    onClick={() => setOpen(c.id)}
                  >
                    <span className="block truncate">{c.title}</span>
                    <span className="block text-xs text-text-muted">{formatJalaliDateTime(c.updated_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Loading>
      </nav>
      <Thread
        key={open ?? "new"}
        tenantId={tenantId}
        streaming={streaming}
        conversationId={open}
        onStarted={(id) => {
          setOpen(id);
          void reloadList();
        }}
        onDeleted={() => {
          setOpen(null);
          void reloadList();
        }}
      />
    </div>
  );
}

function Thread({
  tenantId,
  streaming,
  conversationId,
  onStarted,
  onDeleted,
}: {
  tenantId: string;
  streaming: boolean;
  conversationId: string | null;
  onStarted: (id: string) => void;
  onDeleted: () => void;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loaded, setLoaded] = useState(conversationId === null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<TutorMode>("explain");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  // While a streamed answer arrives: the question asked and the answer shown so far.
  const [pending, setPending] = useState<{ question: string; mode: TutorMode; answer: string } | null>(null);
  const [canStream, setCanStream] = useState(streaming);
  const media = useMediaStatus(tenantId);
  const addText = (t: string) => setText((cur) => (cur.trim() ? `${cur.trimEnd()}\n${t}` : t).slice(0, 2000));
  const mediaError = (msg: string) => setNotice({ tone: "danger", text: msg });

  useLoad<ConversationDetail | null>(
    useCallback(async () => {
      if (conversationId === null) return null;
      try {
        const d = await ai.conversation(tenantId, conversationId);
        setMessages(d.messages);
        setLoaded(true);
        return d;
      } catch (err) {
        setLoadError(errorText(err));
        throw err;
      }
    }, [tenantId, conversationId]),
  );

  async function ask(e: FormEvent) {
    e.preventDefault();
    const message = text.trim();
    if (!message) {
      setNotice({ tone: "danger", text: tr("پرسش خود را بنویسید.", "Write your question.") });
      return;
    }
    setBusy(true);
    setNotice(null);
    const body = { message, mode, conversation_id: conversationId };
    try {
      let r;
      if (canStream) {
        setPending({ question: message, mode, answer: "" });
        try {
          r = await ai.askStream(tenantId, body, (answer) => setPending({ question: message, mode, answer }));
        } catch (err) {
          // Streaming turned off on the server since the page loaded: ask the usual way.
          if (!(err instanceof ApiError && err.status === 404 && err.code === "not_found")) throw err;
          setCanStream(false);
          r = await ai.ask(tenantId, body);
        }
      } else {
        r = await ai.ask(tenantId, body);
      }
      setMessages((m) => [...m, r.question, r.answer]);
      setText("");
      if (conversationId === null) onStarted(r.conversation_id);
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    } finally {
      setPending(null);
      setBusy(false);
    }
  }

  async function remove() {
    if (conversationId === null) return;
    if (!window.confirm(tr("این گفتگو پاک شود؟", "Delete this conversation?"))) return;
    try {
      await ai.deleteConversation(tenantId, conversationId);
      onDeleted();
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    }
  }

  async function rate(m: Message, helpful: boolean) {
    try {
      const next = await ai.feedback(tenantId, m.id, m.helpful === helpful ? null : helpful);
      setMessages((all) => all.map((x) => (x.id === next.id ? next : x)));
    } catch (err) {
      setNotice({ tone: "danger", text: errorText(err) });
    }
  }

  if (loadError) return <Alert>{loadError}</Alert>;
  if (!loaded) return <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>;

  return (
    <section aria-label={tr("گفتگو", "Conversation")} className="flex flex-col gap-4">
      <p className="text-xs text-text-muted">
        {tr(
          "پاسخ‌ها را هوش مصنوعی می‌نویسد و ممکن است اشتباه باشد؛ برای موضوعات مهم از معلم خود بپرسید. اطلاعات شخصی خود را ننویسید.",
          "Answers are written by AI and can be wrong; ask your teacher about anything important. Don't write personal details.",
        )}
      </p>
      {messages.length === 0 && pending === null ? null : (
        <ol aria-live="polite" className="flex flex-col gap-3">
          {messages.map((m) => (
            <li key={m.id} className={m.role === "user" ? bubbleUser : bubbleAssistant}>
              <p className="mb-1 flex items-center gap-1.5 text-xs text-text-muted">
                {m.role === "user" ? <UserRound aria-hidden="true" className="size-3.5" /> : <Sparkles aria-hidden="true" className="size-3.5 text-primary" />}
                {m.role === "user" ? tr("شما", "You") : tr("معلم هوشمند", "AI tutor")}
                {m.role === "user" ? ` · ${modeLabel(m.mode)}` : null}
              </p>
              <p className="whitespace-pre-wrap">{m.content}</p>
              {m.role === "assistant" ? (
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                  {m.citations.length > 0 ? (
                    <span>
                      <span className="text-text-muted">{tr("منبع: ", "Sources: ")}</span>
                      {m.citations.map((c) => (
                        <Badge key={c.n}>{`[${c.n}] ${c.title}`}</Badge>
                      ))}
                    </span>
                  ) : m.grounded ? null : (
                    <span className="text-text-muted">{tr("این پاسخ از محتوای کلاس شما نیامده است.", "This answer isn't based on your class material.")}</span>
                  )}
                  <span className="ms-auto flex gap-1">
                    {media?.tts ? <ListenButton tenantId={tenantId} text={m.content.slice(0, media.tts_max_chars)} onError={mediaError} /> : null}
                    <Button variant="ghost" aria-pressed={m.helpful === true} onClick={() => void rate(m, true)}>
                      {tr("مفید بود", "Helpful")}
                    </Button>
                    <Button variant="ghost" aria-pressed={m.helpful === false} onClick={() => void rate(m, false)}>
                      {tr("مفید نبود", "Not helpful")}
                    </Button>
                  </span>
                </div>
              ) : null}
            </li>
          ))}
          {pending ? (
            <>
              <li className={bubbleUser}>
                <p className="mb-1 flex items-center gap-1.5 text-xs text-text-muted">
                  <UserRound aria-hidden="true" className="size-3.5" />
                  {`${tr("شما", "You")} · ${modeLabel(pending.mode)}`}
                </p>
                <p className="whitespace-pre-wrap">{pending.question}</p>
              </li>
              {/* Not announced piece by piece: the finished answer replaces this item. */}
              <li aria-busy="true" aria-live="off" className={bubbleAssistant}>
                <p className="mb-1 flex items-center gap-1.5 text-xs text-text-muted">
                  <Sparkles aria-hidden="true" className="size-3.5 text-primary" />
                  {tr("معلم هوشمند", "AI tutor")}
                </p>
                <p className="whitespace-pre-wrap" data-testid="tutor-streaming">
                  {pending.answer || tr("در حال نوشتن پاسخ…", "Writing the answer…")}
                  <span aria-hidden="true" className="typing-caret" />
                </p>
              </li>
            </>
          ) : null}
        </ol>
      )}
      <form onSubmit={ask} noValidate className="flex flex-col gap-3" aria-label={tr("پرسش از معلم هوشمند", "Ask the AI tutor")}>
        <div className="max-w-xs">
          <Select id="tutor-mode" label={tr("چه کمکی می‌خواهید؟", "What kind of help?")} value={mode} onChange={(e) => setMode(e.target.value as TutorMode)}>
            {TUTOR_MODES.map((m) => (
              <option key={m} value={m}>
                {modeLabel(m)}
              </option>
            ))}
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="tutor-text" className="text-sm font-medium">
            {tr("پرسش شما", "Your question")}
          </label>
          <textarea id="tutor-text" className={area} value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} />
        </div>
        {media && (media.ocr || media.stt) ? (
          <div className="flex flex-wrap gap-2" role="group" aria-label={tr("پرسش با تصویر یا صدا", "Ask with a photo or your voice")}>
            {media.ocr ? <ImageToText tenantId={tenantId} onText={addText} onError={mediaError} /> : null}
            {media.stt ? <VoiceInput tenantId={tenantId} onText={addText} onError={mediaError} /> : null}
          </div>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={busy}>
            {tr("بپرس", "Ask")}
          </Button>
          {conversationId ? (
            <Button type="button" variant="ghost" onClick={() => void remove()}>
              {tr("پاک کردن گفتگو", "Delete conversation")}
            </Button>
          ) : null}
        </div>
        {notice ? <Alert tone={notice.tone}>{notice.text}</Alert> : null}
      </form>
    </section>
  );
}
