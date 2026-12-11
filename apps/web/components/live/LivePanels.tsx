"use client";

import { useEffect, useRef, useState, type FormEvent, type PointerEvent as ReactPointerEvent } from "react";

import { Alert, Badge, Button, Field } from "@/components/ui";
import { formatJalaliDateTime } from "@/lib/date";
import { tr } from "@/lib/i18n";
import {
  visibleStrokes,
  type Hand,
  type LiveMessage,
  type LiveParticipant,
  type LiveRoom,
  type MessageKind,
  type Poll,
  type PollInput,
  type StrokeData,
  type WhiteboardOp,
} from "@/lib/live";
import { liveQualityLabels, liveRoleLabels } from "@/lib/messages";

import { num } from "../tenant/AssignmentsSection";

const textInput = "min-h-11 w-full min-w-0 rounded-[var(--radius-md)] border border-border bg-surface px-3 text-base";

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-border bg-surface p-3">
      <h2 className="text-sm font-bold">{title}</h2>
      {children}
    </section>
  );
}

// --- Chat and questions ---------------------------------------------------------------------

export function ChatPanel({
  messages,
  chatEnabled,
  canModerate,
  onSend,
  onHide,
  onAnswered,
}: {
  messages: LiveMessage[];
  chatEnabled: boolean;
  canModerate: boolean;
  onSend: (kind: MessageKind, body: string) => Promise<boolean>;
  onHide: (id: string) => void;
  onAnswered: (id: string) => void;
}) {
  const [body, setBody] = useState("");
  const [kind, setKind] = useState<MessageKind>("chat");
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<"all" | "question">("all");
  const list = useRef<HTMLOListElement>(null);
  const shown = messages.filter((m) => filter === "all" || m.kind === "question");

  useEffect(() => {
    const el = list.current;
    if (el && typeof el.scrollTo === "function") el.scrollTo({ top: el.scrollHeight });
  }, [shown.length]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const text = body.trim();
    if (!text) return;
    setBusy(true);
    const ok = await onSend(kind, text);
    setBusy(false);
    if (ok) setBody("");
  }

  return (
    <Panel title={tr("گفتگو و پرسش", "Chat and questions")}>
      <div className="flex gap-2 text-sm" role="group" aria-label={tr("نمایش", "Show")}>
        <Button variant={filter === "all" ? "primary" : "ghost"} aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
          {tr("همه", "All")}
        </Button>
        <Button variant={filter === "question" ? "primary" : "ghost"} aria-pressed={filter === "question"} onClick={() => setFilter("question")}>
          {tr("فقط پرسش‌ها", "Questions only")}
        </Button>
      </div>
      <ol ref={list} aria-live="polite" className="flex max-h-80 flex-col gap-2 overflow-y-auto text-sm">
        {shown.length === 0 ? <li className="text-text-muted">{tr("هنوز پیامی نیست.", "No messages yet.")}</li> : null}
        {shown.map((m) => (
          <li key={m.id} className={`rounded-[var(--radius-md)] px-2 py-1 ${m.kind === "announcement" ? "bg-surface-muted font-semibold" : ""}`}>
            <div className="flex flex-wrap items-center gap-2 text-xs text-text-muted">
              <span className="font-medium text-text">{m.sender_name}</span>
              <span>{liveRoleLabels[m.sender_role]}</span>
              {m.kind === "question" ? <Badge tone={m.answered_at ? "success" : "neutral"}>{m.answered_at ? tr("پاسخ داده شد", "Answered") : tr("پرسش", "Question")}</Badge> : null}
              {m.kind === "announcement" ? <Badge>{tr("اعلان", "Announcement")}</Badge> : null}
              <time dateTime={m.created_at}>{formatJalaliDateTime(m.created_at)}</time>
            </div>
            <p className={m.hidden ? "text-text-muted italic" : "whitespace-pre-wrap break-words"}>
              {m.hidden && m.body === null ? tr("این پیام پنهان شد.", "This message was hidden.") : m.body}
              {m.hidden && m.body !== null ? <span className="ms-1 text-xs">{tr("(پنهان)", "(hidden)")}</span> : null}
            </p>
            {canModerate && !m.hidden ? (
              <div className="flex gap-3 text-xs">
                <button type="button" className="text-accent underline" onClick={() => onHide(m.id)}>
                  {tr("پنهان کردن", "Hide")}
                </button>
                {m.kind === "question" && !m.answered_at ? (
                  <button type="button" className="text-accent underline" onClick={() => onAnswered(m.id)}>
                    {tr("پاسخ داده شد", "Mark answered")}
                  </button>
                ) : null}
              </div>
            ) : null}
          </li>
        ))}
      </ol>
      {chatEnabled || canModerate ? (
        <form onSubmit={submit} className="flex flex-col gap-2">
          <label htmlFor="lv-msg" className="sr-only">
            {tr("متن پیام", "Message text")}
          </label>
          <textarea id="lv-msg" value={body} maxLength={1000} rows={2} className={`${textInput} py-2`} onChange={(e) => setBody(e.target.value)} />
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1 text-sm">
              <input type="radio" name="lv-kind" checked={kind === "chat"} onChange={() => setKind("chat")} />
              {tr("پیام", "Message")}
            </label>
            <label className="flex items-center gap-1 text-sm">
              <input type="radio" name="lv-kind" checked={kind === "question"} onChange={() => setKind("question")} />
              {tr("پرسش از معلم", "Question to the teacher")}
            </label>
            {canModerate ? (
              <label className="flex items-center gap-1 text-sm">
                <input type="radio" name="lv-kind" checked={kind === "announcement"} onChange={() => setKind("announcement")} />
                {tr("اعلان", "Announcement")}
              </label>
            ) : null}
            <Button type="submit" busy={busy} disabled={!body.trim()}>
              {tr("ارسال", "Send")}
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-sm text-text-muted">{tr("گفتگوی این کلاس بسته است.", "Chat is closed in this class.")}</p>
      )}
    </Panel>
  );
}

// --- Polls ----------------------------------------------------------------------------------

export function PollsPanel({
  polls,
  canModerate,
  onCreate,
  onVote,
  onOpen,
  onClose,
}: {
  polls: Poll[];
  canModerate: boolean;
  onCreate: (input: PollInput) => Promise<boolean>;
  onVote: (pollId: string, optionIds: string[]) => void;
  onOpen: (pollId: string) => void;
  onClose: (pollId: string) => void;
}) {
  const visible = canModerate ? polls : polls.filter((p) => p.status !== "draft");
  return (
    <Panel title={tr("نظرسنجی", "Polls")}>
      {visible.length === 0 ? <p className="text-sm text-text-muted">{tr("نظرسنجی‌ای نیست.", "No polls.")}</p> : null}
      {visible.map((p) => (
        <PollCard key={p.id} poll={p} canModerate={canModerate} onVote={onVote} onOpen={onOpen} onClose={onClose} />
      ))}
      {canModerate ? <PollForm onCreate={onCreate} /> : null}
    </Panel>
  );
}

function PollCard({
  poll,
  canModerate,
  onVote,
  onOpen,
  onClose,
}: {
  poll: Poll;
  canModerate: boolean;
  onVote: (pollId: string, optionIds: string[]) => void;
  onOpen: (pollId: string) => void;
  onClose: (pollId: string) => void;
}) {
  const [pick, setPick] = useState<string[]>(poll.my_option_ids);
  const voted = poll.my_option_ids.length > 0;
  const total = poll.options.reduce((n, o) => n + (o.votes ?? 0), 0);
  return (
    <fieldset className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-border p-2">
      <legend className="px-1 text-sm font-medium">{poll.question}</legend>
      <p className="text-xs text-text-muted">
        {poll.status === "open" ? tr("باز", "Open") : poll.status === "closed" ? tr("بسته", "Closed") : tr("پیش‌نویس", "Draft")}
        {poll.voters !== null ? tr(` · ${num(poll.voters)} رأی‌دهنده`, ` · ${poll.voters} voters`) : null}
      </p>
      {poll.options.map((o) => (
        <label key={o.id} className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type={poll.multiple ? "checkbox" : "radio"}
            name={`poll-${poll.id}`}
            disabled={poll.status !== "open"}
            checked={pick.includes(o.id)}
            onChange={(e) => setPick((x) => (poll.multiple ? (e.target.checked ? [...x, o.id] : x.filter((y) => y !== o.id)) : [o.id]))}
          />
          <span className="flex-1">{o.text}</span>
          {o.votes !== null ? (
            <span className="text-xs text-text-muted">
              {num(o.votes)}
              {total > 0 ? tr(` (${num(Math.round((o.votes * 100) / total))}٪)`, ` (${Math.round((o.votes * 100) / total)}%)`) : null}
            </span>
          ) : null}
        </label>
      ))}
      <div className="flex flex-wrap gap-2">
        {poll.status === "open" ? (
          <Button variant="ghost" disabled={pick.length === 0} onClick={() => onVote(poll.id, pick)}>
            {voted ? tr("تغییر رأی", "Change vote") : tr("ثبت رأی", "Vote")}
          </Button>
        ) : null}
        {canModerate && poll.status === "draft" ? (
          <Button variant="ghost" onClick={() => onOpen(poll.id)}>
            {tr("باز کردن", "Open")}
          </Button>
        ) : null}
        {canModerate && poll.status === "open" ? (
          <Button variant="ghost" onClick={() => onClose(poll.id)}>
            {tr("بستن", "Close")}
          </Button>
        ) : null}
      </div>
    </fieldset>
  );
}

function PollForm({ onCreate }: { onCreate: (input: PollInput) => Promise<boolean> }) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState("");
  const [multiple, setMultiple] = useState(false);
  const [visibility, setVisibility] = useState<PollInput["results_visibility"]>("after_close");
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const opts = options.split("\n").map((x) => x.trim()).filter(Boolean);
    if (!question.trim() || opts.length < 2 || opts.length > 10) {
      setError(tr("پرسش و ۲ تا ۱۰ گزینه (هر خط یک گزینه) لازم است.", "A question and 2 to 10 options (one per line) are needed."));
      return;
    }
    setError(null);
    if (await onCreate({ question: question.trim(), options: opts, multiple, results_visibility: visibility, open_now: true })) {
      setQuestion("");
      setOptions("");
    }
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 border-t border-border pt-2">
      <h3 className="text-sm font-medium">{tr("نظرسنجی تازه", "New poll")}</h3>
      {error ? <Alert>{error}</Alert> : null}
      <Field id="lv-poll-q" label={tr("پرسش", "Question")} value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} />
      <label htmlFor="lv-poll-o" className="text-sm font-medium">
        {tr("گزینه‌ها (هر خط یک گزینه)", "Options (one per line)")}
      </label>
      <textarea id="lv-poll-o" rows={3} value={options} className={`${textInput} py-2`} onChange={(e) => setOptions(e.target.value)} />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={multiple} onChange={(e) => setMultiple(e.target.checked)} />
        {tr("چند گزینه‌ای", "Several answers")}
      </label>
      <label htmlFor="lv-poll-v" className="text-sm font-medium">
        {tr("نمایش نتیجه", "Show results")}
      </label>
      <select id="lv-poll-v" value={visibility} className={textInput} onChange={(e) => setVisibility(e.target.value as PollInput["results_visibility"])}>
        <option value="live">{tr("همزمان", "Live")}</option>
        <option value="after_close">{tr("پس از بستن", "After closing")}</option>
        <option value="hidden">{tr("فقط برای معلم", "Teacher only")}</option>
      </select>
      <div>
        <Button type="submit">{tr("ساخت و باز کردن", "Create and open")}</Button>
      </div>
    </form>
  );
}

// --- Raised hands ---------------------------------------------------------------------------

export function HandsPanel({
  hands,
  myId,
  canModerate,
  onRaise,
  onLower,
}: {
  hands: Hand[];
  myId: string;
  canModerate: boolean;
  onRaise: () => void;
  onLower: (participantId?: string) => void;
}) {
  const mine = hands.some((h) => h.participant_id === myId);
  return (
    <Panel title={tr("دست‌های بالا", "Raised hands")}>
      {!canModerate ? (
        <Button variant={mine ? "primary" : "ghost"} aria-pressed={mine} onClick={() => (mine ? onLower() : onRaise())}>
          {mine ? tr("پایین آوردن دست", "Lower my hand") : tr("بالا بردن دست", "Raise my hand")}
        </Button>
      ) : null}
      {hands.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("دستی بالا نیست.", "No hands are raised.")}</p>
      ) : (
        <ol className="flex flex-col gap-1 text-sm">
          {hands.map((h) => (
            <li key={h.participant_id} className="flex items-center justify-between gap-2">
              <span>{h.display_name}</span>
              {canModerate ? (
                <button type="button" className="text-accent underline" onClick={() => onLower(h.participant_id)}>
                  {tr("پایین آوردن", "Lower")}
                </button>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

// --- Participants (moderators) --------------------------------------------------------------

export function ParticipantsPanel({
  participants,
  myId,
  onMute,
  onRemove,
}: {
  participants: LiveParticipant[];
  myId: string;
  onMute: (p: LiveParticipant) => void;
  onRemove: (p: LiveParticipant) => void;
}) {
  const active = participants.filter((p) => p.status === "allowed");
  return (
    <Panel title={tr(`شرکت‌کنندگان (${num(active.filter((p) => p.connected).length)} متصل)`, `Participants (${active.filter((p) => p.connected).length} connected)`)}>
      <ul className="flex flex-col gap-1 text-sm">
        {active.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {p.display_name} <span className="text-xs text-text-muted">{liveRoleLabels[p.role]}</span>
            </span>
            <span className="flex items-center gap-2 text-xs">
              {p.connected ? (
                <Badge tone={p.last_quality === "poor" || p.last_quality === "lost" ? "danger" : "success"}>
                  {p.last_quality ? liveQualityLabels[p.last_quality] : tr("متصل", "Connected")}
                </Badge>
              ) : (
                <Badge>{tr("متصل نیست", "Away")}</Badge>
              )}
              {p.role === "student" && p.connected && p.id !== myId ? (
                <>
                  <button type="button" className="text-accent underline" onClick={() => onMute(p)}>
                    {tr("بی‌صدا", "Mute")}
                  </button>
                  <button type="button" className="text-danger underline" onClick={() => onRemove(p)}>
                    {tr("خارج کردن", "Remove")}
                  </button>
                </>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

// --- Breakout rooms (moderators) ------------------------------------------------------------

/** Spread students over n rooms in roster order (a teacher can then adjust in the next version). */
export function splitIntoRooms(studentIds: string[], n: number): string[][] {
  const rooms: string[][] = Array.from({ length: Math.max(1, n) }, () => []);
  studentIds.forEach((id, i) => rooms[i % rooms.length]!.push(id));
  return rooms;
}

export function BreakoutsPanel({
  rooms,
  participants,
  onOpen,
  onClose,
}: {
  rooms: LiveRoom[];
  participants: LiveParticipant[];
  onOpen: (rooms: { name: string; participant_ids: string[] }[]) => void;
  onClose: () => void;
}) {
  const [count, setCount] = useState("2");
  const breakouts = rooms.filter((r) => r.kind === "breakout" && r.status === "open");
  const names = new Map(participants.map((p) => [p.id, p.display_name]));
  const students = participants.filter((p) => p.role === "student" && p.status === "allowed").map((p) => p.id);
  return (
    <Panel title={tr("اتاق‌های گروهی", "Breakout rooms")}>
      {breakouts.length > 0 ? (
        <>
          <ul className="flex flex-col gap-2 text-sm">
            {breakouts.map((r) => (
              <li key={r.id}>
                <span className="font-medium">{r.name}</span>: {r.participant_ids.map((id) => names.get(id) ?? "—").join(tr("، ", ", ")) || "—"}
              </li>
            ))}
          </ul>
          <Button variant="ghost" onClick={onClose}>
            {tr("بستن اتاق‌ها و بازگشت همه", "Close rooms and bring everyone back")}
          </Button>
        </>
      ) : (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const n = Math.min(50, Math.max(1, Number(count) || 1));
            onOpen(splitIntoRooms(students, n).map((ids, i) => ({ name: tr(`گروه ${num(i + 1)}`, `Group ${i + 1}`), participant_ids: ids })));
          }}
        >
          <div className="w-32">
            <Field id="lv-rooms" inputMode="numeric" label={tr("تعداد گروه", "Groups")} value={count} onChange={(e) => setCount(e.target.value)} />
          </div>
          <Button type="submit" variant="ghost" disabled={students.length === 0}>
            {tr("تقسیم دانش‌آموزان", "Split the students")}
          </Button>
        </form>
      )}
    </Panel>
  );
}

// --- Whiteboard -----------------------------------------------------------------------------

const COLORS = ["#1f2937", "#dc2626", "#2563eb", "#16a34a", "#ca8a04"];

export function WhiteboardPanel({
  ops,
  canDraw,
  canClear,
  myId,
  onStroke,
  onErase,
  onClear,
}: {
  ops: WhiteboardOp[];
  canDraw: boolean;
  canClear: boolean;
  myId: string;
  onStroke: (s: StrokeData) => void;
  onErase: (seq: number) => void;
  onClear: () => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const current = useRef<[number, number][] | null>(null);
  const [color, setColor] = useState(COLORS[0]!);
  const [width, setWidth] = useState(3);
  const strokes = visibleStrokes(ops);
  const mineLast = [...ops].reverse().find((o) => o.kind === "stroke" && o.author_participant_id === myId && strokes.some((s) => s.seq === o.seq));

  useEffect(() => {
    const el = canvas.current;
    const ctx = el?.getContext?.("2d");
    if (!el || !ctx) return;
    const w = el.width;
    const h = el.height;
    ctx.clearRect(0, 0, w, h);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    for (const { data } of strokes) {
      ctx.globalAlpha = data.tool === "highlighter" ? 0.35 : 1;
      ctx.strokeStyle = data.color;
      ctx.lineWidth = data.width;
      ctx.beginPath();
      data.points.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x * w, y * h) : ctx.lineTo(x * w, y * h)));
      if (data.points.length === 1) ctx.lineTo(data.points[0]![0] * w + 0.1, data.points[0]![1] * h);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }, [strokes]);

  const point = (e: ReactPointerEvent<HTMLCanvasElement>): [number, number] => {
    const r = e.currentTarget.getBoundingClientRect();
    const clamp = (v: number) => Math.min(1, Math.max(0, v));
    return [clamp((e.clientX - r.left) / (r.width || 1)), clamp((e.clientY - r.top) / (r.height || 1))];
  };

  return (
    <Panel title={tr("تخته سفید", "Whiteboard")}>
      <canvas
        ref={canvas}
        width={960}
        height={540}
        role="img"
        aria-label={tr(`تخته سفید با ${num(strokes.length)} خط`, `Whiteboard with ${strokes.length} strokes`)}
        className={`aspect-video w-full rounded-[var(--radius-md)] border border-border bg-white ${canDraw ? "cursor-crosshair touch-none" : ""}`}
        onPointerDown={(e) => {
          if (!canDraw) return;
          e.currentTarget.setPointerCapture?.(e.pointerId);
          current.current = [point(e)];
        }}
        onPointerMove={(e) => {
          if (current.current && current.current.length < 2000) current.current.push(point(e));
        }}
        onPointerUp={() => {
          const pts = current.current;
          current.current = null;
          if (pts && pts.length > 0) onStroke({ points: pts, color, width, tool: "pen" });
        }}
      />
      {canDraw ? (
        <div className="flex flex-wrap items-center gap-2" role="toolbar" aria-label={tr("ابزار تخته", "Board tools")}>
          {COLORS.map((c) => (
            <button
              key={c}
              type="button"
              aria-label={tr(`رنگ ${c}`, `Colour ${c}`)}
              aria-pressed={color === c}
              onClick={() => setColor(c)}
              className={`size-8 rounded-full border-2 ${color === c ? "border-accent" : "border-border"}`}
              style={{ background: c }}
            />
          ))}
          <label className="flex items-center gap-1 text-sm">
            {tr("ضخامت", "Width")}
            <input type="range" min={1} max={20} value={width} onChange={(e) => setWidth(Number(e.target.value))} />
          </label>
          <Button variant="ghost" disabled={!mineLast} onClick={() => mineLast && onErase(mineLast.seq)}>
            {tr("برگرداندن آخرین خط من", "Undo my last stroke")}
          </Button>
          {canClear ? (
            <Button variant="ghost" onClick={onClear}>
              {tr("پاک کردن تخته", "Clear the board")}
            </Button>
          ) : null}
        </div>
      ) : (
        <p className="text-xs text-text-muted">{tr("فقط معلم و افراد مجاز روی تخته می‌نویسند.", "Only the teacher and allowed students draw on the board.")}</p>
      )}
    </Panel>
  );
}
