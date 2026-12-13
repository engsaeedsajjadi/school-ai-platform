// @vitest-environment node
import "fake-indexeddb/auto";

import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, type Changes, type LearnerContent, type Note, type SyncOp, type SyncResult } from "@/lib/api";
import { mergeProgress, emptyProgress, SyncEngine, type SyncApi } from "@/lib/offline/engine";
import { DB_NAME, OfflineStore, wipeOfflineData } from "@/lib/offline/store";

const owner = { userId: "u1", tenantId: "t1", displayName: "دانش‌آموز" };

const content = (id: string, over: Partial<LearnerContent> = {}): LearnerContent => ({
  id,
  school_id: "s1",
  kind: "lesson",
  title: `درس ${id}`,
  description: null,
  body: "متن",
  course_id: null,
  course_title: null,
  unit_id: null,
  unit_title: null,
  unit_position: null,
  subject_name: null,
  required: false,
  downloadable: true,
  available_until: null,
  version: null,
  updated_at: null,
  row_version: 1,
  ...over,
});

const changes = (over: Partial<Changes> = {}): Changes => ({
  cursor: "100",
  full: true,
  server_time: new Date().toISOString(),
  contents: [],
  content_ids: [],
  paths: [],
  path_ids: [],
  progress: [],
  notes: [],
  ...over,
});

/** A server double that applies the same rules as the API for what these tests need. */
class FakeServer implements SyncApi {
  seen = new Map<string, SyncResult>();
  notes = new Map<string, Note>();
  calls: { ops: SyncOp[] }[] = [];
  failNext = false;
  feed: (cursor: string | null) => Changes = () => changes();

  sync = async (_tid: string, _client: string, ops: SyncOp[]) => {
    this.calls.push({ ops });
    if (this.failNext) {
      this.failNext = false;
      throw new ApiError(0, "network_error", "Network error", null);
    }
    const results = ops.map((op) => {
      const prior = this.seen.get(op.op_id);
      if (prior) return { ...prior, duplicate: true };
      let r: SyncResult;
      if (op.kind === "note") {
        const current = this.notes.get(op.content_id);
        if ((current?.row_version ?? 0) !== op.base_version) {
          r = { op_id: op.op_id, status: "conflict", duplicate: false, error: "version_conflict", progress: null, note: current ?? null };
        } else {
          const note = { content_id: op.content_id, body: op.body, updated_at: op.occurred_at, row_version: (current?.row_version ?? 0) + 1 };
          this.notes.set(op.content_id, note);
          r = { op_id: op.op_id, status: "applied", duplicate: false, error: null, progress: null, note };
        }
      } else {
        r = { op_id: op.op_id, status: "applied", duplicate: false, error: null, progress: mergeProgress(emptyProgress(op.content_id), op), note: null };
      }
      this.seen.set(op.op_id, r);
      return r;
    });
    return { results, server_time: new Date().toISOString() };
  };

  changes = async (_tid: string, cursor: string | null) => this.feed(cursor);

  download = async (): Promise<Awaited<ReturnType<SyncApi["download"]>>> => {
    throw new Error("not used");
  };
}

afterEach(async () => {
  await wipeOfflineData();
});

describe("offline store", () => {
  it("encrypts every record and the queue at rest", async () => {
    const store = await OfflineStore.open();
    await store.put("note", "c1", { body: "یادداشت محرمانه" }, Date.now() + 60_000);
    await store.enqueue({ op_id: "o1", body: "یادداشت محرمانه" });
    expect(await store.get("note", "c1")).toEqual({ body: "یادداشت محرمانه" });
    store.close();
    // Read the raw database: no plaintext anywhere.
    const raw = await new Promise<string>((resolve) => {
      const r = indexedDB.open(DB_NAME);
      r.onsuccess = () => {
        const tx = r.result.transaction(["records", "queue"]);
        const a = tx.objectStore("records").getAll();
        const b = tx.objectStore("queue").getAll();
        tx.oncomplete = () => {
          const text = new TextDecoder();
          const dump = [...a.result, ...b.result]
            .map((row: { sealed: { data: ArrayBuffer } }) => text.decode(row.sealed.data))
            .join("|");
          r.result.close();
          resolve(dump);
        };
      };
    });
    expect(raw).not.toContain("محرمانه");
  });

  it("drops expired records instead of showing them", async () => {
    const store = await OfflineStore.open();
    await store.put("content", "old", content("old"), Date.now() - 1);
    await store.put("content", "new", content("new"), Date.now() + 60_000);
    expect((await store.all<LearnerContent>("content")).map((c) => c.id)).toEqual(["new"]);
    expect(await store.purgeExpired()).toEqual([{ kind: "content", id: "old" }]);
    store.close();
  });

  it("wipes another account's copy when a different user starts", async () => {
    const server = new FakeServer();
    const a = await SyncEngine.start(owner, server);
    await a.recordProgress("c1", { viewed: true });
    a.close();
    const b = await SyncEngine.start({ ...owner, userId: "u2" }, server);
    const snap = await b.snapshot();
    expect(snap.pending).toBe(0);
    expect(snap.progress).toEqual({});
    expect(snap.owner?.userId).toBe("u2");
    b.close();
  });
});

describe("sync engine", () => {
  it("keeps offline work queued until the server answers, and never applies it twice", async () => {
    const server = new FakeServer();
    server.feed = () => changes({ contents: [content("c1")], content_ids: ["c1"] });
    const engine = await SyncEngine.start(owner, server);
    await engine.recordProgress("c1", { viewed: true, time_spent_seconds: 30, percent: 40 });
    let snap = await engine.snapshot();
    expect(snap.pending).toBe(1);
    expect(snap.progress.c1?.percent).toBe(40); // shown at once, before any sync

    server.failNext = true; // the network drops during the sync
    await expect(engine.sync()).rejects.toBeInstanceOf(ApiError);
    expect((await engine.snapshot()).pending).toBe(1);

    await engine.sync();
    snap = await engine.snapshot();
    expect(snap.pending).toBe(0);
    expect(snap.contents.map((c) => c.id)).toEqual(["c1"]);
    // Both attempts carried the same operation id.
    expect(new Set(server.calls.map((c) => c.ops[0]!.op_id)).size).toBe(1);
    expect(snap.lastSync).not.toBeNull();
    engine.close();
  });

  it("sends a change made while a sync is already running, without waiting for the next one", async () => {
    const server = new FakeServer();
    server.feed = () => changes({ contents: [content("c1")], content_ids: ["c1"] });
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const slowChanges = server.changes;
    server.changes = async (tid, cursor) => {
      await gate; // the first pull is still in flight
      return slowChanges(tid, cursor);
    };
    const engine = await SyncEngine.start(owner, server);
    const first = engine.sync();
    await engine.saveNote("c1", "پس از ارسال نوشته شد");
    const second = engine.sync();
    const third = engine.sync(); // shares the same follow-up run
    expect(third).toBe(second);
    release();
    await Promise.all([first, second]);
    expect((await engine.snapshot()).pending).toBe(0);
    expect(server.notes.get("c1")?.body).toBe("پس از ارسال نوشته شد");
    expect(server.calls.filter((c) => c.ops.length > 0)).toHaveLength(1);
    engine.close();
  });

  it("turns a note edited on two devices into a conflict the learner resolves", async () => {
    const server = new FakeServer();
    server.notes.set("c1", { content_id: "c1", body: "از گوشی", updated_at: null, row_version: 1 });
    const engine = await SyncEngine.start(owner, server);
    await engine.saveNote("c1", "از رایانه"); // based on version 0: stale
    await engine.sync();
    let snap = await engine.snapshot();
    expect(snap.conflicts).toEqual([{ content_id: "c1", mine: "از رایانه", server: expect.objectContaining({ body: "از گوشی" }) }]);
    expect(snap.notes.c1?.body).toBe("از گوشی");
    await engine.resolveConflict("c1", "mine");
    await engine.sync();
    snap = await engine.snapshot();
    expect(snap.conflicts).toEqual([]);
    expect(server.notes.get("c1")).toMatchObject({ body: "از رایانه", row_version: 2 });
    expect(snap.notes.c1).toMatchObject({ body: "از رایانه", row_version: 2 });
    engine.close();
  });

  it("sends only the latest unsent edit of a note", async () => {
    const server = new FakeServer();
    const engine = await SyncEngine.start(owner, server);
    await engine.saveNote("c1", "اول");
    await engine.saveNote("c1", "دوم");
    expect((await engine.snapshot()).pending).toBe(1);
    await engine.sync();
    expect(server.notes.get("c1")?.body).toBe("دوم");
    engine.close();
  });

  it("drops items that are no longer visible and re-pulls when one is missing", async () => {
    const server = new FakeServer();
    const cursors: (string | null)[] = [];
    let round = 0;
    server.feed = (cursor) => {
      cursors.push(cursor);
      round += 1;
      if (round === 1) return changes({ contents: [content("a"), content("b")], content_ids: ["a", "b"] });
      if (round === 2) return changes({ full: false, contents: [], content_ids: ["b", "c"] }); // c is new to us
      return changes({ contents: [content("b"), content("c")], content_ids: ["b", "c"] });
    };
    const engine = await SyncEngine.start(owner, server);
    await engine.sync();
    await engine.sync();
    const snap = await engine.snapshot();
    expect(snap.contents.map((c) => c.id).sort()).toEqual(["b", "c"]);
    expect(cursors).toEqual([null, "100", null]);
    engine.close();
  });

  it("resumes offline from the stored copy, and not after it expired", async () => {
    const server = new FakeServer();
    server.feed = () => changes({ contents: [content("a")], content_ids: ["a"] });
    const engine = await SyncEngine.start(owner, server);
    await engine.sync();
    engine.close();
    const offline = await SyncEngine.resume(server);
    expect(offline).not.toBeNull();
    expect((await offline!.snapshot()).contents.map((c) => c.id)).toEqual(["a"]);
    await offline!.store.setOwner(owner, Date.now() - 1);
    offline!.close();
    expect(await SyncEngine.resume(server)).toBeNull();
  });

  describe("keeping a file", () => {
    const pdf = new Blob(["%PDF-1.7 test"], { type: "application/pdf" });
    const kept = new Map<string, Response>();

    const start = async (answer: () => Response) => {
      const server = new FakeServer();
      server.feed = () => changes({ contents: [content("a")], content_ids: ["a"] });
      server.download = async () =>
        ({
          url: "/api/v1/files/token",
          expires_at: new Date(Date.now() + 60_000).toISOString(),
          offline_expires_at: new Date(Date.now() + 60_000).toISOString(),
          version: { id: "v1", file_name: "a.pdf", mime_type: "application/pdf", size_bytes: pdf.size },
        }) as Awaited<ReturnType<SyncApi["download"]>>;
      vi.stubGlobal("fetch", async () => answer());
      vi.stubGlobal("caches", {
        open: async () => ({ put: async (url: string, res: Response) => void kept.set(url, res) }),
        delete: async () => kept.clear(),
      });
      const engine = await SyncEngine.start(owner, server);
      await engine.sync();
      return engine;
    };

    afterEach(() => {
      vi.unstubAllGlobals();
      kept.clear();
    });

    it("keeps a file that arrived whole", async () => {
      const engine = await start(() => new Response(pdf));
      await engine.saveFile(content("a"));
      expect((await kept.get("/offline-files/v1")!.blob()).size).toBe(pdf.size);
      expect((await engine.snapshot()).files.a).toBeDefined();
      engine.close();
    });

    it.each([
      ["an empty 204 from a download manager", () => new Response(null, { status: 204 })],
      ["a truncated body", () => new Response(pdf.slice(0, 4))],
    ])("does not claim to have kept %s", async (_name, answer) => {
      const engine = await start(answer);
      await expect(engine.saveFile(content("a"))).rejects.toMatchObject({ code: "download_incomplete" });
      expect(kept.size).toBe(0);
      expect((await engine.snapshot()).files.a).toBeUndefined();
      engine.close();
    });
  });
});
