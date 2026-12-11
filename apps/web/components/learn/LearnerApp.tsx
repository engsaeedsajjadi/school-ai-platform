"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { lms, type LearnerContent } from "@/lib/api";
import { formatJalaliDateTime, toPersianDigits } from "@/lib/date";
import { tr } from "@/lib/i18n";
import { contentKindLabels } from "@/lib/messages";
import { playableUrl, type SyncEngine, type Snapshot } from "@/lib/offline/engine";

import { Alert, Badge, Button, Card } from "../ui";
import { errorText } from "../tenant/shared";

const MEDIA_REPORT_SECONDS = 15;

function useSnapshot(engine: SyncEngine): Snapshot | null {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      void engine.snapshot().then((s) => {
        if (alive) setSnap(s);
      });
    load();
    const off = engine.subscribe(load);
    return () => {
      alive = false;
      off();
    };
  }, [engine]);
  return snap;
}

/** Ask the service worker to wake us for a sync once the network is back (where supported). */
function requestBackgroundSync(): void {
  if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
  void navigator.serviceWorker.ready
    .then((reg) => (reg as ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } }).sync?.register("school-sync"))
    .catch(() => undefined);
}

/**
 * The learner's library, read from the device's encrypted copy, so it works the same online
 * and offline. `online` says whether there is a signed-in session to sync with.
 */
export function LearnerApp({ engine, online }: { engine: SyncEngine; online: boolean }) {
  const snap = useSnapshot(engine);
  const [openId, setOpenId] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const syncNow = useCallback(async () => {
    if (!online) return;
    setSyncing(true);
    setError(null);
    try {
      await engine.sync();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSyncing(false);
    }
  }, [engine, online]);

  useEffect(() => {
    void engine.purgeExpired();
    if (!online) return;
    const first = window.setTimeout(() => void syncNow(), 0);
    const onMessage = (e: MessageEvent) => {
      if ((e.data as { type?: string } | null)?.type === "sync") void syncNow();
    };
    navigator.serviceWorker?.addEventListener("message", onMessage);
    const timer = window.setInterval(() => void syncNow(), 60_000);
    return () => {
      navigator.serviceWorker?.removeEventListener("message", onMessage);
      window.clearInterval(timer);
      window.clearTimeout(first);
    };
  }, [engine, online, syncNow]);

  if (!snap) return <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>;
  const open = snap.contents.find((c) => c.id === openId) ?? null;
  const record = async (contentId: string, fields: Parameters<SyncEngine["recordProgress"]>[1]) => {
    await engine.recordProgress(contentId, fields);
    if (online) void syncNow();
    else requestBackgroundSync();
  };

  return (
    <div className="flex flex-col gap-5">
      <section aria-label={tr("وضعیت همگام‌سازی", "Sync status")} className="flex flex-wrap items-center gap-3 text-sm">
        <Badge tone={online ? "success" : "danger"}>{online ? tr("آنلاین", "Online") : tr("آفلاین", "Offline")}</Badge>
        <span role="status">
          {snap.pending > 0
            ? tr(`${toPersianDigits(snap.pending)} تغییر در انتظار ارسال`, `${snap.pending} change(s) waiting to be sent`)
            : tr("همه تغییرها ارسال شده‌اند", "All changes are sent")}
        </span>
        <span className="text-text-muted">
          {tr("آخرین همگام‌سازی:", "Last sync:")}{" "}
          {snap.lastSync ? formatJalaliDateTime(new Date(snap.lastSync)) : tr("هنوز انجام نشده", "not yet")}
        </span>
        {online ? (
          <Button variant="ghost" busy={syncing} onClick={() => void syncNow()}>
            {tr("همگام‌سازی", "Sync now")}
          </Button>
        ) : null}
      </section>
      {error ? <Alert>{error}</Alert> : null}
      {snap.conflicts.map((c) => (
        <ConflictCard key={c.content_id} engine={engine} conflict={c} title={snap.contents.find((x) => x.id === c.content_id)?.title ?? ""}
          onResolved={() => (online ? void syncNow() : requestBackgroundSync())}
        />
      ))}
      {open ? (
        <ContentViewer
          key={open.id}
          engine={engine}
          content={open}
          snap={snap}
          online={online}
          onClose={() => setOpenId(null)}
          record={record}
          onNoteSaved={() => (online ? void syncNow() : requestBackgroundSync())}
        />
      ) : null}
      <PathsCard snap={snap} onOpen={setOpenId} />
      <LibraryCard engine={engine} snap={snap} online={online} onOpen={setOpenId} />
    </div>
  );
}

function progressText(percent: number): string {
  return tr(`${toPersianDigits(percent)}٪`, `${percent}%`);
}

function PathsCard({ snap, onOpen }: { snap: Snapshot; onOpen: (id: string) => void }) {
  if (snap.paths.length === 0) return null;
  const byId = new Map(snap.contents.map((c) => [c.id, c]));
  return (
    <Card title={tr("مسیرهای یادگیری", "Learning paths")}>
      <div className="flex flex-col gap-4">
        {snap.paths.map((p) => {
          const items = p.items.filter((i) => byId.has(i.content_id));
          const done = items.filter((i) => (snap.progress[i.content_id]?.completed_at ?? null) !== null).length;
          return (
            <section key={p.id} aria-label={p.title} className="flex flex-col gap-2">
              <h3 className="text-sm font-bold">
                {p.title}{" "}
                <span className="font-normal text-text-muted">
                  {tr(`(${toPersianDigits(done)} از ${toPersianDigits(items.length)} تمام‌شده)`, `(${done} of ${items.length} done)`)}
                </span>
              </h3>
              <ol className="flex flex-col gap-1 text-sm">
                {items.map((i) => {
                  const c = byId.get(i.content_id)!;
                  const percent = snap.progress[c.id]?.percent ?? 0;
                  return (
                    <li key={i.content_id} className="flex items-center gap-2">
                      <span className="text-text-muted">{toPersianDigits(i.position)}.</span>
                      <button type="button" className="text-accent underline" onClick={() => onOpen(c.id)}>
                        {c.title}
                      </button>
                      {i.required ? <Badge>{tr("الزامی", "Required")}</Badge> : <Badge>{tr("اختیاری", "Optional")}</Badge>}
                      <span className="text-text-muted">{progressText(percent)}</span>
                    </li>
                  );
                })}
              </ol>
            </section>
          );
        })}
      </div>
    </Card>
  );
}

function LibraryCard({
  engine,
  snap,
  online,
  onOpen,
}: {
  engine: SyncEngine;
  snap: Snapshot;
  online: boolean;
  onOpen: (id: string) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Group by course, then unit (chapter) order.
  const groups = new Map<string, LearnerContent[]>();
  const sorted = [...snap.contents].sort(
    (a, b) =>
      (a.course_title ?? "").localeCompare(b.course_title ?? "", "fa") ||
      (a.unit_position ?? 999) - (b.unit_position ?? 999) ||
      a.title.localeCompare(b.title, "fa"),
  );
  for (const c of sorted) {
    const key = c.course_title ?? tr("سایر محتواها", "Other content");
    groups.set(key, [...(groups.get(key) ?? []), c]);
  }
  const keep = async (c: LearnerContent) => {
    setBusy(c.id);
    setError(null);
    try {
      await engine.saveFile(c);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  };
  return (
    <Card title={tr("محتوای آموزشی من", "My learning content")}>
      {error ? <Alert>{error}</Alert> : null}
      {snap.contents.length === 0 ? (
        <p className="text-sm text-text-muted">{tr("هنوز محتوایی برای شما منتشر نشده است.", "Nothing has been published to you yet.")}</p>
      ) : (
        <div className="flex flex-col gap-5">
          {[...groups.entries()].map(([course, items]) => (
            <section key={course} aria-label={course} className="flex flex-col gap-2">
              <h3 className="text-sm font-bold">{course}</h3>
              <ul className="flex flex-col gap-2">
                {items.map((c) => {
                  const p = snap.progress[c.id];
                  const file = snap.files[c.id];
                  const stale = file && c.version && file.versionId !== c.version.id;
                  return (
                    <li key={c.id} className="flex flex-wrap items-center gap-2 rounded-[var(--radius-md)] border border-border p-3 text-sm">
                      <button type="button" className="font-semibold text-accent underline" onClick={() => onOpen(c.id)}>
                        {c.title}
                      </button>
                      <Badge>{contentKindLabels[c.kind]}</Badge>
                      {c.unit_title ? <span className="text-text-muted">{c.unit_title}</span> : null}
                      {c.required ? <Badge tone="danger">{tr("الزامی", "Required")}</Badge> : null}
                      <span aria-label={tr(`پیشرفت ${c.title}`, `Progress of ${c.title}`)}>
                        {p?.completed_at ? <Badge tone="success">{tr("تمام‌شده", "Done")}</Badge> : progressText(p?.percent ?? 0)}
                      </span>
                      {c.kind === "lesson" ? (
                        <Badge tone="success">{tr("در دسترس آفلاین", "Available offline")}</Badge>
                      ) : file && !stale ? (
                        <>
                          <Badge tone="success">{tr("ذخیره‌شده برای آفلاین", "Kept for offline")}</Badge>
                          <button type="button" className="text-xs text-danger underline" onClick={() => void engine.removeFile(c.id)}>
                            {tr(`حذف نسخه آفلاین ${c.title}`, `Remove offline copy of ${c.title}`)}
                          </button>
                        </>
                      ) : c.downloadable && online ? (
                        <Button variant="ghost" busy={busy === c.id} onClick={() => void keep(c)}>
                          {stale ? tr(`به‌روزرسانی نسخه آفلاین ${c.title}`, `Update offline copy of ${c.title}`) : tr(`ذخیره ${c.title} برای آفلاین`, `Keep ${c.title} offline`)}
                        </Button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </Card>
  );
}

function ConflictCard({
  engine,
  conflict,
  title,
  onResolved,
}: {
  engine: SyncEngine;
  conflict: Snapshot["conflicts"][number];
  title: string;
  onResolved: () => void;
}) {
  const resolve = (keep: "server" | "mine") => void engine.resolveConflict(conflict.content_id, keep).then(onResolved);
  return (
    <Alert>
      <div className="flex flex-col gap-2">
        <p className="font-semibold">
          {tr(`یادداشت «${title}» در دستگاه دیگری هم تغییر کرده است.`, `Your note on "${title}" was also changed on another device.`)}
        </p>
        <p>{tr("نسخه سرور:", "Server version:")} {conflict.server?.body || "—"}</p>
        <p>{tr("نسخه این دستگاه:", "This device:")} {conflict.mine || "—"}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => resolve("server")}>
            {tr("نگه‌داشتن نسخه سرور", "Keep the server version")}
          </Button>
          <Button variant="ghost" onClick={() => resolve("mine")}>
            {tr("جایگزینی با نسخه این دستگاه", "Replace it with this device's version")}
          </Button>
        </div>
      </div>
    </Alert>
  );
}

function ContentViewer({
  engine,
  content,
  snap,
  online,
  onClose,
  record,
  onNoteSaved,
}: {
  engine: SyncEngine;
  content: LearnerContent;
  snap: Snapshot;
  online: boolean;
  onClose: () => void;
  record: (id: string, fields: Parameters<SyncEngine["recordProgress"]>[1]) => Promise<void>;
  onNoteSaved: () => void;
}) {
  const progress = snap.progress[content.id];
  const file = snap.files[content.id];
  const [src, setSrc] = useState<string | null>(null);
  const [srcError, setSrcError] = useState<string | null>(null);
  const viewed = useRef(false);

  // One "viewed" event per opening.
  useEffect(() => {
    if (viewed.current) return;
    viewed.current = true;
    void record(content.id, { viewed: true });
  }, [content.id, record]);

  // Offline copy first; otherwise a short-lived signed URL while online.
  useEffect(() => {
    if (content.kind === "lesson" || !content.version) return;
    let alive = true;
    let blobUrl: string | null = null;
    void (async () => {
      const local = file && file.versionId === content.version!.id ? await playableUrl(file.versionId) : null;
      if (local) {
        if (local.startsWith("blob:")) blobUrl = local;
        if (alive) setSrc(local);
        return;
      }
      if (!online) {
        if (alive) setSrcError(tr("این فایل برای استفاده آفلاین ذخیره نشده است.", "This file was not kept for offline use."));
        return;
      }
      try {
        const d = await lms.download(engine.tenantId, content.id, "view");
        if (alive) setSrc(d.url);
      } catch (err) {
        if (alive) setSrcError(errorText(err));
      }
    })();
    return () => {
      alive = false;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [content, file, online, engine]);

  return (
    <Card
      title={content.title}
      actions={
        <Button variant="ghost" onClick={onClose}>
          {tr("بستن", "Close")}
        </Button>
      }
    >
      <div className="flex flex-col gap-4">
        <p className="text-sm text-text-muted">
          {contentKindLabels[content.kind]}
          {content.course_title ? ` · ${content.course_title}` : ""}
          {content.unit_title ? ` · ${content.unit_title}` : ""}
          {" · "}
          {tr("پیشرفت:", "Progress:")} {progressText(progress?.percent ?? 0)}
        </p>
        {content.description ? <p className="text-sm">{content.description}</p> : null}
        {content.kind === "lesson" ? (
          <article className="leading-8 whitespace-pre-line">{content.body}</article>
        ) : srcError ? (
          <Alert>{srcError}</Alert>
        ) : !src ? (
          <p className="text-sm text-text-muted">{tr("در حال آماده‌سازی فایل…", "Preparing the file…")}</p>
        ) : content.kind === "video" || content.kind === "audio" ? (
          <MediaPlayer kind={content.kind} src={src} title={content.title} startAt={progress?.position_seconds ?? 0} onProgress={(f) => void record(content.id, f)} />
        ) : content.kind === "image" ? (
          // eslint-disable-next-line @next/next/no-img-element -- signed or offline URL, not a static asset
          <img src={src} alt={content.title} className="max-h-[70vh] max-w-full rounded-[var(--radius-md)]" />
        ) : (
          <a href={src} target="_blank" rel="noopener" className="text-accent underline">
            {tr(`باز کردن فایل ${content.title}`, `Open the file ${content.title}`)}
          </a>
        )}
        {progress?.completed_at ? (
          <Badge tone="success">{tr("این محتوا را تمام کرده‌اید", "You have finished this")}</Badge>
        ) : (
          <div>
            <Button variant="ghost" onClick={() => void record(content.id, { completed: true })}>
              {tr("علامت‌گذاری به‌عنوان تمام‌شده", "Mark as done")}
            </Button>
          </div>
        )}
        <NoteEditor engine={engine} contentId={content.id} note={snap.notes[content.id]} onSaved={onNoteSaved} />
      </div>
    </Card>
  );
}

function MediaPlayer({
  kind,
  src,
  title,
  startAt,
  onProgress,
}: {
  kind: "video" | "audio";
  src: string;
  title: string;
  startAt: number;
  onProgress: (fields: { position_seconds: number; percent?: number; time_spent_seconds: number; completed?: boolean }) => void;
}) {
  const last = useRef({ at: 0, reported: 0 });
  const report = (el: HTMLMediaElement, completed = false) => {
    const position = Math.floor(el.currentTime);
    const spent = Math.max(0, Math.min(position - last.current.at, MEDIA_REPORT_SECONDS * 4));
    last.current = { at: position, reported: Date.now() };
    const percent = el.duration > 0 ? Math.min(100, Math.floor((el.currentTime / el.duration) * 100)) : undefined;
    onProgress({ position_seconds: position, percent, time_spent_seconds: spent, ...(completed ? { completed: true } : {}) });
  };
  const props = {
    src,
    controls: true,
    "aria-label": title,
    className: "w-full",
    onLoadedMetadata: (e: React.SyntheticEvent<HTMLMediaElement>) => {
      if (startAt > 0 && startAt < e.currentTarget.duration) e.currentTarget.currentTime = startAt;
      last.current = { at: Math.floor(e.currentTarget.currentTime), reported: Date.now() };
    },
    onTimeUpdate: (e: React.SyntheticEvent<HTMLMediaElement>) => {
      if (Date.now() - last.current.reported >= MEDIA_REPORT_SECONDS * 1000) report(e.currentTarget);
    },
    onPause: (e: React.SyntheticEvent<HTMLMediaElement>) => report(e.currentTarget),
    onEnded: (e: React.SyntheticEvent<HTMLMediaElement>) => report(e.currentTarget, true),
  };
  return kind === "video" ? <video {...props} /> : <audio {...props} />;
}

function NoteEditor({
  engine,
  contentId,
  note,
  onSaved,
}: {
  engine: SyncEngine;
  contentId: string;
  note: Snapshot["notes"][string] | undefined;
  onSaved: () => void;
}) {
  const [body, setBody] = useState(note?.body ?? "");
  const [saved, setSaved] = useState(false);
  const id = `note-${contentId}`;
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        void engine.saveNote(contentId, body).then(() => {
          setSaved(true);
          onSaved();
        });
      }}
    >
      <label htmlFor={id} className="text-sm font-medium">
        {tr("یادداشت من", "My note")}
      </label>
      <textarea
        id={id}
        value={body}
        onChange={(e) => {
          setBody(e.target.value);
          setSaved(false);
        }}
        rows={4}
        maxLength={20000}
        className="w-full rounded-[var(--radius-md)] border border-border bg-surface p-3 text-base"
      />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="ghost">
          {tr("ذخیره یادداشت", "Save note")}
        </Button>
        {note?.pending ? (
          <span className="text-xs text-text-muted" role="status">
            {tr("روی این دستگاه ذخیره شد؛ پس از اتصال ارسال می‌شود.", "Saved on this device; it will be sent when online.")}
          </span>
        ) : saved ? (
          <span className="text-xs text-success" role="status">
            {tr("ذخیره شد.", "Saved.")}
          </span>
        ) : null}
      </div>
    </form>
  );
}
