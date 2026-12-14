/**
 * Offline-first learning (ADR-0016). The UI reads only the local copy; this engine keeps it in
 * step with the server:
 *
 * - push: operations made on this device (progress, notes) wait in an encrypted queue, each
 *   with a unique op_id, and go to POST /sync in order. A retry after a lost answer sends the
 *   same op_id, so the server answers from its record instead of applying it twice.
 * - pull: GET /sync/changes with the last cursor. Items no longer visible are dropped (and
 *   their offline files deleted); if the server lists an item this device never got, the
 *   next pull is a full one.
 * - conflicts: a note edited on two devices comes back as "conflict" with the server's text;
 *   the learner chooses (keep theirs, or save their own on top). Progress never conflicts:
 *   the server merges it.
 */

import {
  ApiError,
  lms,
  type Changes,
  type LearnerContent,
  type LearnerPath,
  type Note,
  type NoteOp,
  type Progress,
  type ProgressOp,
  type SyncOp,
  type SyncResult,
} from "@/lib/api";

import { FILES_CACHE, OfflineStore, type Owner } from "./store";

/** How long a device keeps its copy without a successful sync. */
export const OFFLINE_TTL_MS = 14 * 24 * 3600 * 1000;
const BATCH = 200;

export type OfflineFile = {
  id: string; // content id
  versionId: string;
  mime: string;
  size: number;
  fileName: string;
  expiresAt: number;
};

export type NoteConflict = { content_id: string; mine: string; server: Note | null };

export type LocalNote = Note & { pending?: boolean };

export type SyncApi = Pick<typeof lms, "sync" | "changes" | "download">;

export type Snapshot = {
  owner: Owner | null;
  contents: LearnerContent[];
  paths: LearnerPath[];
  progress: Record<string, Progress>;
  notes: Record<string, LocalNote>;
  files: Record<string, OfflineFile>;
  conflicts: NoteConflict[];
  pending: number;
  lastSync: number | null;
};

export function newId(): string {
  return crypto.randomUUID();
}

export function emptyProgress(contentId: string): Progress {
  return {
    content_id: contentId,
    percent: 0,
    position_seconds: 0,
    time_spent_seconds: 0,
    view_count: 0,
    first_viewed_at: null,
    last_viewed_at: null,
    completed_at: null,
    updated_at: null,
    row_version: 0,
  };
}

/** The same merge the server applies (ADR-0016), so the screen shows offline work at once. */
export function mergeProgress(p: Progress, op: ProgressOp): Progress {
  const out = { ...p };
  if (op.percent !== undefined) out.percent = Math.max(out.percent, op.percent);
  if (op.completed) {
    out.percent = 100;
    out.completed_at ??= op.occurred_at;
  }
  if (op.position_seconds !== undefined) out.position_seconds = op.position_seconds;
  out.time_spent_seconds += op.time_spent_seconds ?? 0;
  if (op.viewed) {
    out.view_count += 1;
    out.first_viewed_at ??= op.occurred_at;
    out.last_viewed_at = op.occurred_at;
  }
  return out;
}

export class SyncEngine {
  private running: Promise<void> | null = null;
  private again: Promise<void> | null = null;
  private listeners = new Set<() => void>();

  constructor(
    readonly store: OfflineStore,
    readonly tenantId: string,
    private readonly api: SyncApi = lms,
  ) {}

  /** Bind the store to this user and tenant; another owner's copy is wiped first. */
  static async start(owner: Owner, api: SyncApi = lms): Promise<SyncEngine> {
    const store = await OfflineStore.open();
    const current = await store.getOwner();
    if (current && (current.userId !== owner.userId || current.tenantId !== owner.tenantId)) {
      await store.clear();
      if (typeof caches !== "undefined") await caches.delete(FILES_CACHE);
    }
    await store.setOwner(owner, Date.now() + OFFLINE_TTL_MS);
    return new SyncEngine(store, owner.tenantId, api);
  }

  /** Open the existing copy without a session (offline). Null if there is none, or it expired. */
  static async resume(api: SyncApi = lms): Promise<SyncEngine | null> {
    const store = await OfflineStore.open();
    const owner = await store.getOwner();
    // Close what is not handed over: an open connection blocks the next wipe of the copy.
    if (!owner) {
      store.close();
      return null;
    }
    if (owner.expiresAt <= Date.now()) {
      await store.clear();
      store.close();
      if (typeof caches !== "undefined") await caches.delete(FILES_CACHE);
      return null;
    }
    return new SyncEngine(store, owner.tenantId, api);
  }

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private changed(): void {
    for (const l of this.listeners) l();
  }

  async snapshot(): Promise<Snapshot> {
    const owner = await this.store.getOwner();
    const [contents, paths, progress, notes, files, conflicts] = await Promise.all([
      this.store.all<LearnerContent>("content"),
      this.store.all<LearnerPath>("path"),
      this.store.all<Progress>("progress"),
      this.store.all<LocalNote>("note"),
      this.store.all<OfflineFile>("file"),
      this.store.all<NoteConflict>("conflict"),
    ]);
    return {
      owner: owner ? { userId: owner.userId, tenantId: owner.tenantId, displayName: owner.displayName } : null,
      contents,
      paths,
      progress: Object.fromEntries(progress.map((p) => [p.content_id, p])),
      notes: Object.fromEntries(notes.map((n) => [n.content_id, n])),
      files: Object.fromEntries(files.map((f) => [f.id, f])),
      conflicts,
      pending: await this.store.queueSize(),
      lastSync: (await this.store.getSetting<number>("lastSync")) ?? null,
    };
  }

  private expiry(): number {
    return Date.now() + OFFLINE_TTL_MS;
  }

  private async clientId(): Promise<string> {
    let id = await this.store.getSetting<string>("clientId");
    if (!id) {
      id = `web-${newId().replaceAll("-", "").slice(0, 20)}`;
      await this.store.setSetting("clientId", id);
    }
    return id;
  }

  // --- Recording (works offline) ---------------------------------------------------------------

  async recordProgress(
    contentId: string,
    fields: Omit<ProgressOp, "kind" | "op_id" | "content_id" | "occurred_at">,
  ): Promise<void> {
    const op: ProgressOp = { kind: "progress", op_id: newId(), content_id: contentId, occurred_at: new Date().toISOString(), ...fields };
    await this.store.enqueue(op);
    const current = (await this.store.get<Progress>("progress", contentId)) ?? emptyProgress(contentId);
    await this.store.put("progress", contentId, mergeProgress(current, op), this.expiry());
    this.changed();
  }

  /** Save a note on top of the version this device last saw from the server. */
  async saveNote(contentId: string, body: string, baseVersion?: number): Promise<void> {
    const local = await this.store.get<LocalNote>("note", contentId);
    // The base is the last version the server confirmed, even after several offline edits.
    const base = baseVersion ?? (local ? local.row_version : 0);
    // Only the latest unsent edit of a note needs to go: drop older queued ones.
    const queued = await this.store.queued<SyncOp>();
    await this.store.dequeue(queued.filter((o) => o.kind === "note" && o.content_id === contentId).map((o) => o.op_id));
    const op: NoteOp = { kind: "note", op_id: newId(), content_id: contentId, occurred_at: new Date().toISOString(), body, base_version: base };
    await this.store.enqueue(op);
    await this.store.put(
      "note",
      contentId,
      { content_id: contentId, body, updated_at: op.occurred_at, row_version: base, pending: true } satisfies LocalNote,
      this.expiry(),
    );
    await this.store.remove("conflict", [contentId]);
    this.changed();
  }

  async resolveConflict(contentId: string, keep: "server" | "mine", body?: string): Promise<void> {
    const conflict = await this.store.get<NoteConflict>("conflict", contentId);
    if (!conflict) return;
    if (keep === "server") {
      await this.store.remove("conflict", [contentId]);
      if (conflict.server) await this.store.put("note", contentId, conflict.server, this.expiry());
      else await this.store.remove("note", [contentId]);
      this.changed();
      return;
    }
    await this.saveNote(contentId, body ?? conflict.mine, conflict.server?.row_version ?? 0);
  }

  // --- Sync ----------------------------------------------------------------------------------

  /**
   * Push, then pull. A call made while a run is in progress waits for it and then runs once
   * more, so a change recorded after that run's push still goes out now. Calls made during the
   * same run share that one follow-up. Throws ApiError on failure.
   */
  sync(): Promise<void> {
    if (this.running) {
      this.again ??= this.running.catch(() => undefined).then(() => {
        this.again = null;
        return this.sync();
      });
      return this.again;
    }
    this.running = (async () => {
      try {
        await this.push();
        await this.pull();
        await this.store.setSetting("lastSync", Date.now());
        const owner = await this.store.getOwner();
        if (owner) await this.store.setOwner(owner, this.expiry());
      } finally {
        this.running = null;
        this.changed();
      }
    })();
    return this.running;
  }

  async push(): Promise<SyncResult[]> {
    const all: SyncResult[] = [];
    for (;;) {
      const ops = (await this.store.queued<SyncOp>()).slice(0, BATCH);
      if (ops.length === 0) return all;
      const { results } = await this.api.sync(this.tenantId, await this.clientId(), ops);
      const byId = new Map(ops.map((o) => [o.op_id, o]));
      for (const r of results) {
        const op = byId.get(r.op_id);
        if (!op) continue;
        if (r.progress) await this.store.put("progress", r.progress.content_id, r.progress, this.expiry());
        if (op.kind === "note") await this.settleNote(op, r);
      }
      await this.store.dequeue(results.map((r) => r.op_id));
      all.push(...results);
    }
  }

  private async settleNote(op: NoteOp, r: SyncResult): Promise<void> {
    if (r.status === "applied" && r.note) {
      // A newer local edit may already be queued; keep showing it.
      const local = await this.store.get<LocalNote>("note", op.content_id);
      const queuedNewer = (await this.store.queued<SyncOp>()).some(
        (o) => o.kind === "note" && o.content_id === op.content_id && o.op_id !== op.op_id,
      );
      if (!queuedNewer || !local) await this.store.put("note", op.content_id, r.note, this.expiry());
    } else if (r.status === "conflict") {
      await this.store.put(
        "conflict",
        op.content_id,
        { content_id: op.content_id, mine: op.body, server: r.note } satisfies NoteConflict,
        this.expiry(),
      );
      if (r.note) await this.store.put("note", op.content_id, r.note, this.expiry());
    }
  }

  async pull(full = false): Promise<Changes> {
    const cursor = full ? null : ((await this.store.getSetting<string>("cursor")) ?? null);
    const changes = await this.api.changes(this.tenantId, cursor);
    const exp = this.expiry();
    await this.store.putMany("content", changes.contents.map((c) => ({ id: c.id, value: c })), exp);
    await this.store.putMany("path", changes.paths.map((p) => ({ id: p.id, value: p })), exp);
    // Server progress and notes replace the local ones, except a note with an unsent edit.
    const queuedNotes = new Set(
      (await this.store.queued<SyncOp>()).filter((o) => o.kind === "note").map((o) => o.content_id),
    );
    await this.store.putMany("progress", changes.progress.map((p) => ({ id: p.content_id, value: p })), exp);
    await this.store.putMany(
      "note",
      changes.notes.filter((n) => !queuedNotes.has(n.content_id)).map((n) => ({ id: n.content_id, value: n })),
      exp,
    );
    // Whatever is no longer visible goes, offline files included.
    const visible = new Set(changes.content_ids);
    const goneContents = (await this.store.ids("content")).filter((id) => !visible.has(id));
    await this.store.remove("content", goneContents);
    await this.dropFiles(goneContents);
    const paths = new Set(changes.path_ids);
    await this.store.remove("path", (await this.store.ids("path")).filter((id) => !paths.has(id)));
    await this.store.setSetting("cursor", changes.cursor);
    if (!changes.full) {
      const have = new Set(await this.store.ids("content"));
      const havePaths = new Set(await this.store.ids("path"));
      if (changes.content_ids.some((id) => !have.has(id)) || changes.path_ids.some((id) => !havePaths.has(id))) {
        // Something became visible without changing (for example a new enrollment).
        return this.pull(true);
      }
    }
    return changes;
  }

  // --- Offline files -------------------------------------------------------------------------

  /** Keep the item's current file on this device (Cache Storage, served by the service worker). */
  async saveFile(content: LearnerContent): Promise<OfflineFile> {
    const d = await this.api.download(this.tenantId, content.id, "offline");
    const res = await fetch(d.url, { credentials: "same-origin" });
    if (!res.ok) throw new ApiError(res.status, "download_failed", "Download failed", null);
    const blob = await res.blob();
    // Download managers (IDM and the like) can take a download over and hand the page an empty
    // 204, which counts as `ok`. Never tell the learner a file is kept when it is not all there.
    if (blob.size !== d.version.size_bytes) {
      throw new ApiError(res.status, "download_incomplete", "Download incomplete", null);
    }
    const cache = await caches.open(FILES_CACHE);
    await cache.put(
      fileUrl(d.version.id),
      new Response(blob, {
        headers: {
          "Content-Type": d.version.mime_type,
          "Content-Length": String(blob.size),
          "X-Offline-Expires": d.offline_expires_at ?? "",
        },
      }),
    );
    const until = d.offline_expires_at ? Date.parse(d.offline_expires_at) : Date.now() + OFFLINE_TTL_MS;
    const file: OfflineFile = {
      id: content.id,
      versionId: d.version.id,
      mime: d.version.mime_type,
      size: d.version.size_bytes,
      fileName: d.version.file_name,
      expiresAt: until,
    };
    await this.store.put("file", content.id, file, until);
    this.changed();
    return file;
  }

  async removeFile(contentId: string): Promise<void> {
    await this.dropFiles([contentId]);
    this.changed();
  }

  private async dropFiles(contentIds: string[]): Promise<void> {
    if (contentIds.length === 0) return;
    const files = (await Promise.all(contentIds.map((id) => this.store.get<OfflineFile>("file", id)))).filter(
      (f): f is OfflineFile => f !== null,
    );
    if (typeof caches !== "undefined") {
      const cache = await caches.open(FILES_CACHE);
      await Promise.all(files.map((f) => cache.delete(fileUrl(f.versionId))));
    }
    await this.store.remove("file", contentIds);
  }

  /** Remove expired records and the files that went with them. */
  async purgeExpired(): Promise<void> {
    const gone = await this.store.purgeExpired();
    const files = gone.filter((g) => g.kind === "file").map((g) => g.id);
    if (files.length && typeof caches !== "undefined") {
      // Their records are gone, so match cached files by what is still recorded.
      const keep = new Set((await this.store.all<OfflineFile>("file")).map((f) => fileUrl(f.versionId)));
      const cache = await caches.open(FILES_CACHE);
      for (const req of await cache.keys()) {
        if (!keep.has(new URL(req.url).pathname)) await cache.delete(req);
      }
    }
    if (gone.length) this.changed();
  }

  close(): void {
    this.store.close();
  }
}

/** Where the service worker serves a kept file from. */
export function fileUrl(versionId: string): string {
  return `/offline-files/${encodeURIComponent(versionId)}`;
}

/** A URL a media element can play: the service worker's route, or a blob without one. */
export async function playableUrl(versionId: string): Promise<string | null> {
  if (typeof caches === "undefined") return null;
  const cache = await caches.open(FILES_CACHE);
  const hit = await cache.match(fileUrl(versionId));
  if (!hit) return null;
  if (typeof navigator !== "undefined" && navigator.serviceWorker?.controller) return fileUrl(versionId);
  return URL.createObjectURL(await hit.blob());
}
