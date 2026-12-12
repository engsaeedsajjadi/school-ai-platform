"use client";

// REM-008: private messages, files shared in class and guests (D-101, D-102). The rules live
// in the API; these panels only show what it allows and say plainly who can read what.

import { useState, type FormEvent } from "react";

import { Alert, Badge, Button } from "@/components/ui";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  guestLink,
  type GuestInvite,
  type LiveFile,
  type LiveGuest,
  type LiveMessage,
  type LiveParticipant,
  type LiveSession,
} from "@/lib/live";
import { liveRoleLabels } from "@/lib/messages";

import { Panel } from "./LivePanels";

const textInput = "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base";
const STAFF = new Set(["host", "moderator"]);

export function privateNotice(): string {
  return tr(
    "پیام خصوصی فقط با معلم و کادر کلاس است. معلمان این کلاس و مسئول حفاظت مدرسه می‌توانند پیام‌های خصوصی را ببینند.",
    "Private messages are only with the teacher and class staff. This class's teachers and the school's safeguarding lead can read private messages.",
  );
}

// --- Private messages -----------------------------------------------------------------------

export function PrivateChatPanel({
  messages,
  participants,
  myId,
  canModerate,
  enabled,
  onSend,
  onReport,
}: {
  messages: LiveMessage[];
  participants: LiveParticipant[];
  myId: string;
  canModerate: boolean;
  enabled: boolean;
  onSend: (recipientId: string, body: string) => Promise<boolean>;
  onReport: (m: LiveMessage) => void;
}) {
  // A student may pick only staff; staff may pick anyone (the API enforces the same).
  const choices = participants.filter((p) => p.id !== myId && p.status === "allowed" && (canModerate || STAFF.has(p.role)));
  const [to, setTo] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const recipient = to || choices[0]?.id || "";
  const thread = messages.filter((m) => m.kind === "private");

  async function submit(e: FormEvent) {
    e.preventDefault();
    const text = body.trim();
    if (!text || !recipient) return;
    setBusy(true);
    const ok = await onSend(recipient, text);
    setBusy(false);
    if (ok) setBody("");
  }

  return (
    <Panel title={tr("پیام خصوصی", "Private messages")}>
      <p className="text-xs text-text-muted" role="note">
        {privateNotice()}
      </p>
      <ol aria-live="polite" className="flex max-h-60 flex-col gap-2 overflow-y-auto text-sm">
        {thread.length === 0 ? <li className="text-text-muted">{tr("پیام خصوصی ندارید.", "No private messages.")}</li> : null}
        {thread.map((m) => (
          <li key={m.id} className="rounded-[var(--radius-md)] bg-surface-muted px-2 py-1">
            <div className="flex flex-wrap items-center gap-2 text-xs text-text-muted">
              <span className="font-medium text-text">{m.sender_participant_id === myId ? tr("شما", "You") : m.sender_name}</span>
              <span aria-hidden="true">←</span>
              <span>{m.recipient_participant_id === myId ? tr("شما", "You") : m.recipient_name}</span>
              <time dateTime={m.created_at}>{formatJalaliDateTime(m.created_at)}</time>
            </div>
            <p className="whitespace-pre-wrap break-words">{m.body ?? tr("این پیام پنهان شد.", "This message was hidden.")}</p>
            {m.sender_participant_id !== myId ? (
              <button type="button" className="text-xs text-accent underline" onClick={() => onReport(m)}>
                {tr("گزارش این پیام", "Report this message")}
              </button>
            ) : null}
          </li>
        ))}
      </ol>
      {enabled || canModerate ? (
        choices.length ? (
          <form onSubmit={submit} className="flex flex-col gap-2">
            <label htmlFor="lv-dm-to" className="text-sm">
              {tr("به", "To")}
            </label>
            <select id="lv-dm-to" className={textInput} value={recipient} onChange={(e) => setTo(e.target.value)}>
              {choices.map((p) => (
                <option key={p.id} value={p.id}>
                  {`${p.display_name} · ${liveRoleLabels[p.role]}`}
                </option>
              ))}
            </select>
            <label htmlFor="lv-dm-body" className="sr-only">
              {tr("نوشتن پیام خصوصی", "Private message text")}
            </label>
            <textarea id="lv-dm-body" value={body} maxLength={1000} rows={2} className={`${textInput} py-2`} onChange={(e) => setBody(e.target.value)} />
            <div>
              <Button type="submit" busy={busy} disabled={!body.trim()}>
                {tr("فرستادن پیام خصوصی", "Send privately")}
              </Button>
            </div>
          </form>
        ) : (
          <p className="text-sm text-text-muted">{tr("کسی برای پیام خصوصی در کلاس نیست.", "There is nobody in class to write to.")}</p>
        )
      ) : (
        <p className="text-sm text-text-muted">{tr("معلم پیام خصوصی را بسته است.", "The teacher has turned private messages off.")}</p>
      )}
    </Panel>
  );
}

/** A student (or anyone) reports a message to the school's safeguarding staff. */
export function ReportMessageForm({ message, onSubmit, onCancel }: { message: LiveMessage; onSubmit: (description: string) => Promise<boolean>; onCancel: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Panel title={tr("گزارش به مسئول حفاظت مدرسه", "Report to the school's safeguarding lead")}>
      <p className="text-sm">
        {tr("پیام", "Message")}: <q className="break-words">{message.body}</q>
      </p>
      <form
        className="flex flex-col gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          const ok = await onSubmit(text.trim());
          setBusy(false);
          if (ok) onCancel();
        }}
      >
        <label htmlFor="lv-report" className="text-sm">
          {tr("چه اتفاقی افتاد؟ (دست‌کم ۱۰ نویسه)", "What happened? (at least 10 characters)")}
        </label>
        <textarea id="lv-report" rows={3} maxLength={4000} className={`${textInput} py-2`} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="flex gap-2">
          <Button type="submit" busy={busy} disabled={text.trim().length < 10}>
            {tr("ثبت گزارش", "Send the report")}
          </Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            {tr("انصراف", "Cancel")}
          </Button>
        </div>
      </form>
    </Panel>
  );
}

// --- Files ----------------------------------------------------------------------------------

function size(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function FilesPanel({
  files,
  canUpload,
  onUpload,
  onOpen,
  onDelete,
}: {
  files: LiveFile[];
  canUpload: boolean;
  onUpload: (file: File) => Promise<boolean>;
  onOpen: (f: LiveFile) => void;
  onDelete: (f: LiveFile) => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Panel title={tr("فایل‌های کلاس", "Class files")}>
      <ul className="flex flex-col gap-2 text-sm">
        {files.length === 0 ? <li className="text-text-muted">{tr("فایلی به اشتراک گذاشته نشده است.", "No files shared yet.")}</li> : null}
        {files.map((f) => (
          <li key={f.id} className="flex flex-wrap items-center justify-between gap-2">
            <button type="button" className="break-all text-start text-accent underline" onClick={() => onOpen(f)}>
              {f.file_name}
            </button>
            <span className="text-xs text-text-muted">{`${size(f.size_bytes)} · ${f.uploader_name} · ${liveRoleLabels[f.uploader_role]}`}</span>
            {f.can_delete ? (
              <button type="button" className="text-xs text-accent underline" onClick={() => onDelete(f)}>
                {tr("حذف", "Delete")}
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {canUpload ? (
        <label className="flex flex-col gap-1 text-sm">
          {tr("اشتراک فایل (PDF، Word، PowerPoint یا تصویر)", "Share a file (PDF, Word, PowerPoint or an image)")}
          <input
            type="file"
            accept=".pdf,.docx,.pptx,image/png,image/jpeg,image/webp"
            disabled={busy}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setBusy(true);
              await onUpload(file);
              setBusy(false);
            }}
          />
        </label>
      ) : null}
    </Panel>
  );
}

// --- Class settings (moderators) ------------------------------------------------------------

export function ClassSettingsPanel({ session, onChange }: { session: LiveSession; onChange: (patch: Partial<Pick<LiveSession, "chat_enabled" | "private_chat_enabled" | "students_can_share_files" | "guests_allowed">>) => void }) {
  const rows: [keyof Pick<LiveSession, "chat_enabled" | "private_chat_enabled" | "students_can_share_files" | "guests_allowed">, string][] = [
    ["chat_enabled", tr("گفتگوی عمومی برای دانش‌آموزان", "Class chat for students")],
    ["private_chat_enabled", tr("پیام خصوصی دانش‌آموز به معلم", "Students' private messages to the teacher")],
    ["students_can_share_files", tr("اشتراک فایل توسط دانش‌آموزان", "Students may share files")],
    ["guests_allowed", tr("ورود مهمان با لینک دعوت و تأیید معلم", "Guests with an invite link and the teacher's admission")],
  ];
  return (
    <Panel title={tr("تنظیمات کلاس", "Class settings")}>
      <ul className="flex flex-col gap-2 text-sm">
        {rows.map(([key, label]) => (
          <li key={key}>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={session[key]} onChange={(e) => onChange({ [key]: e.target.checked })} />
              {label}
            </label>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

// --- Guests ---------------------------------------------------------------------------------

/** Everyone in class is told when a guest is present, by the name the guest gave. */
export function GuestBanner({ guests }: { guests: LiveGuest[] }) {
  const inClass = guests.filter((g) => g.status === "admitted");
  if (!inClass.length) return null;
  return (
    <Alert tone="success">
      {tr("مهمان در کلاس حضور دارد", "A guest is in this class")}: {inClass.map((g) => g.display_name).join("، ")}
    </Alert>
  );
}

export function GuestsPanel({
  guests,
  invites,
  origin,
  onInvite,
  onRevoke,
  onDecide,
}: {
  guests: LiveGuest[];
  invites: GuestInvite[];
  origin: string;
  onInvite: (input: { label: string; max_uses: number; expires_in_minutes: number }) => Promise<string | null>;
  onRevoke: (id: string) => void;
  onDecide: (g: LiveGuest, decision: "admit" | "deny" | "remove", media?: { can_unmute: boolean; can_video: boolean }) => void;
}) {
  const [label, setLabel] = useState("");
  const [uses, setUses] = useState(1);
  const [minutes, setMinutes] = useState(120);
  const [link, setLink] = useState<string | null>(null);
  const [video, setVideo] = useState(true);
  const waiting = guests.filter((g) => g.status === "waiting");
  const admitted = guests.filter((g) => g.status === "admitted");
  return (
    <Panel title={tr("مهمان‌ها", "Guests")}>
      <p className="text-xs text-text-muted" role="note">
        {tr(
          "لینک دعوت کسی را وارد کلاس نمی‌کند: مهمان نام خود را می‌نویسد و منتظر می‌ماند تا شما تأیید کنید. مهمان فقط صدا و تصویر دارد و نام دانش‌آموزان، گفتگو و فایل‌ها را نمی‌بیند.",
          "An invite link lets nobody in by itself: the guest gives a name and waits for you to admit them. Guests get audio and video only and never see students' names, chat or files.",
        )}
      </p>
      {waiting.length ? (
        <section aria-label={tr("در انتظار تأیید", "Waiting to be admitted")} className="flex flex-col gap-2">
          <h3 className="text-sm font-bold">{tr("در انتظار تأیید", "Waiting to be admitted")}</h3>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={video} onChange={(e) => setVideo(e.target.checked)} />
            {tr("اجازه دوربین برای مهمان", "Let the guest use a camera")}
          </label>
          <ul className="flex flex-col gap-2 text-sm">
            {waiting.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{g.display_name}</span>
                <Badge>{g.invite_label}</Badge>
                <Button onClick={() => onDecide(g, "admit", { can_unmute: true, can_video: video })}>{tr("پذیرش", "Admit")}</Button>
                <Button variant="ghost" onClick={() => onDecide(g, "deny")}>
                  {tr("رد", "Refuse")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {admitted.length ? (
        <ul className="flex flex-col gap-2 text-sm">
          {admitted.map((g) => (
            <li key={g.id} className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{g.display_name}</span>
              <Badge tone={g.connected ? "success" : "neutral"}>{g.connected ? tr("وصل", "Connected") : tr("وصل نیست", "Not connected")}</Badge>
              <Button variant="ghost" onClick={() => onDecide(g, "remove")}>
                {tr("خارج کردن", "Remove")}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <form
        className="flex flex-col gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          const token = await onInvite({ label: label.trim(), max_uses: uses, expires_in_minutes: minutes });
          if (token) {
            setLink(guestLink(origin, token));
            setLabel("");
          }
        }}
      >
        <label htmlFor="lv-inv-label" className="text-sm">
          {tr("برای چه کسی؟ (فقط برای شما نمایش داده می‌شود)", "Who is it for? (shown to you only)")}
        </label>
        <input id="lv-inv-label" className={textInput} maxLength={100} value={label} onChange={(e) => setLabel(e.target.value)} />
        <div className="flex flex-wrap gap-2">
          <label className="flex items-center gap-1 text-sm">
            {tr("تعداد استفاده", "Uses")}
            <input type="number" min={1} max={50} className={`${textInput} w-20`} value={uses} onChange={(e) => setUses(Number(e.target.value) || 1)} />
          </label>
          <label className="flex items-center gap-1 text-sm">
            {tr("اعتبار (دقیقه)", "Valid for (minutes)")}
            <input type="number" min={5} max={1440} className={`${textInput} w-24`} value={minutes} onChange={(e) => setMinutes(Number(e.target.value) || 120)} />
          </label>
        </div>
        <div>
          <Button type="submit" disabled={!label.trim()}>
            {tr("ساخت لینک دعوت", "Make an invite link")}
          </Button>
        </div>
      </form>
      {link ? (
        <div className="flex flex-col gap-1 text-sm" role="status">
          <p>{tr("این لینک فقط یک بار نمایش داده می‌شود:", "This link is shown only once:")}</p>
          <input readOnly className={`${textInput} font-mono text-xs`} value={link} dir="ltr" onFocus={(e) => e.target.select()} aria-label={tr("لینک دعوت", "Invite link")} />
        </div>
      ) : null}
      {invites.some((i) => !i.revoked) ? (
        <ul className="flex flex-col gap-1 text-xs text-text-muted">
          {invites
            .filter((i) => !i.revoked)
            .map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-2">
                <span>{`${i.label} · ${i.uses}/${i.max_uses} · ${tr("تا", "until")} ${formatJalaliDateTime(i.expires_at)}`}</span>
                <button type="button" className="text-accent underline" onClick={() => onRevoke(i.id)}>
                  {tr("باطل کردن", "Revoke")}
                </button>
              </li>
            ))}
        </ul>
      ) : null}
    </Panel>
  );
}
