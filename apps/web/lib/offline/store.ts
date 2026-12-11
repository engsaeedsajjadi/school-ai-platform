/**
 * The device's offline copy (ADR-0016): IndexedDB, every record encrypted with AES-GCM under
 * a non-extractable key that never leaves this browser profile. Each record carries an
 * expiry; an expired copy is wiped instead of shown. The copy belongs to one user in one
 * tenant: another account signing in on this browser wipes it first, and signing out wipes
 * it (wipeOfflineData). No token or password is ever stored here.
 */

export const DB_NAME = "school-offline";
const DB_VERSION = 1;
export const FILES_CACHE = "school-offline-files";

export type RecordKind = "content" | "path" | "progress" | "note" | "file" | "conflict";

export type Owner = { userId: string; tenantId: string; displayName: string };

type Sealed = { iv: Uint8Array<ArrayBuffer>; data: ArrayBuffer };
type StoredRecord = { key: string; kind: RecordKind; id: string; expiresAt: number; sealed: Sealed };
type StoredOp = { opId: string; seq: number; sealed: Sealed };

function req<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}

function done(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB_NAME, DB_VERSION);
    r.onupgradeneeded = () => {
      const db = r.result;
      db.createObjectStore("kv");
      const records = db.createObjectStore("records", { keyPath: "key" });
      records.createIndex("kind", "kind");
      db.createObjectStore("queue", { keyPath: "opId" }).createIndex("seq", "seq");
    };
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
    r.onblocked = () => reject(new Error("offline store is blocked by another tab"));
  });
}

const enc = new TextEncoder();
const dec = new TextDecoder();

export class OfflineStore {
  private constructor(
    private readonly db: IDBDatabase,
    private readonly key: CryptoKey,
  ) {}

  /** Open (and create) the store. */
  static async open(): Promise<OfflineStore> {
    const db = await openDb();
    let key = (await req(db.transaction("kv").objectStore("kv").get("key"))) as CryptoKey | undefined;
    if (!key) {
      // Non-extractable: script on this origin can use it, but nobody can read it out.
      key = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
      const tx = db.transaction("kv", "readwrite");
      tx.objectStore("kv").put(key, "key");
      await done(tx);
    }
    return new OfflineStore(db, key);
  }

  close(): void {
    this.db.close();
  }

  private async seal(value: unknown): Promise<Sealed> {
    const iv = crypto.getRandomValues(new Uint8Array(new ArrayBuffer(12)));
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, this.key, enc.encode(JSON.stringify(value)));
    return { iv, data };
  }

  private async open_<T>(sealed: Sealed): Promise<T> {
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: sealed.iv }, this.key, sealed.data);
    return JSON.parse(dec.decode(plain)) as T;
  }

  // --- Plain settings (no personal data): cursor, device id, timestamps ----------------------

  async getSetting<T>(name: string): Promise<T | undefined> {
    return (await req(this.db.transaction("kv").objectStore("kv").get(`s:${name}`))) as T | undefined;
  }

  async setSetting(name: string, value: unknown): Promise<void> {
    const tx = this.db.transaction("kv", "readwrite");
    tx.objectStore("kv").put(value, `s:${name}`);
    await done(tx);
  }

  // --- Owner ---------------------------------------------------------------------------------

  async getOwner(): Promise<(Owner & { expiresAt: number }) | null> {
    const sealed = (await req(this.db.transaction("kv").objectStore("kv").get("owner"))) as
      | { expiresAt: number; sealed: Sealed }
      | undefined;
    if (!sealed) return null;
    return { ...(await this.open_<Owner>(sealed.sealed)), expiresAt: sealed.expiresAt };
  }

  async setOwner(owner: Owner, expiresAt: number): Promise<void> {
    const sealed = await this.seal(owner);
    const tx = this.db.transaction("kv", "readwrite");
    tx.objectStore("kv").put({ expiresAt, sealed }, "owner");
    await done(tx);
  }

  // --- Records -------------------------------------------------------------------------------

  async put(kind: RecordKind, id: string, value: unknown, expiresAt: number): Promise<void> {
    const sealed = await this.seal(value);
    const tx = this.db.transaction("records", "readwrite");
    tx.objectStore("records").put({ key: `${kind}:${id}`, kind, id, expiresAt, sealed } satisfies StoredRecord);
    await done(tx);
  }

  async putMany(kind: RecordKind, items: { id: string; value: unknown }[], expiresAt: number): Promise<void> {
    const sealed = await Promise.all(items.map(async (i) => ({ id: i.id, sealed: await this.seal(i.value) })));
    const tx = this.db.transaction("records", "readwrite");
    const store = tx.objectStore("records");
    for (const i of sealed) store.put({ key: `${kind}:${i.id}`, kind, id: i.id, expiresAt, sealed: i.sealed } satisfies StoredRecord);
    await done(tx);
  }

  async get<T>(kind: RecordKind, id: string): Promise<T | null> {
    const row = (await req(this.db.transaction("records").objectStore("records").get(`${kind}:${id}`))) as
      | StoredRecord
      | undefined;
    if (!row || row.expiresAt <= Date.now()) return null;
    return this.open_<T>(row.sealed);
  }

  async all<T>(kind: RecordKind): Promise<T[]> {
    const rows = (await req(
      this.db.transaction("records").objectStore("records").index("kind").getAll(kind),
    )) as StoredRecord[];
    const now = Date.now();
    return Promise.all(rows.filter((r) => r.expiresAt > now).map((r) => this.open_<T>(r.sealed)));
  }

  async ids(kind: RecordKind): Promise<string[]> {
    const rows = (await req(
      this.db.transaction("records").objectStore("records").index("kind").getAll(kind),
    )) as StoredRecord[];
    return rows.map((r) => r.id);
  }

  async remove(kind: RecordKind, ids: string[]): Promise<void> {
    if (ids.length === 0) return;
    const tx = this.db.transaction("records", "readwrite");
    for (const id of ids) tx.objectStore("records").delete(`${kind}:${id}`);
    await done(tx);
  }

  /** Drop every record past its expiry; returns the ids per kind that went. */
  async purgeExpired(): Promise<{ kind: RecordKind; id: string }[]> {
    const rows = (await req(this.db.transaction("records").objectStore("records").getAll())) as StoredRecord[];
    const now = Date.now();
    const gone = rows.filter((r) => r.expiresAt <= now);
    if (gone.length) {
      const tx = this.db.transaction("records", "readwrite");
      for (const r of gone) tx.objectStore("records").delete(r.key);
      await done(tx);
    }
    return gone.map((r) => ({ kind: r.kind, id: r.id }));
  }

  // --- Operation queue (changes made offline, in order) --------------------------------------

  async enqueue<T extends { op_id: string }>(op: T): Promise<void> {
    const seq = Date.now() * 1000 + Math.floor(Math.random() * 1000);
    const sealed = await this.seal(op);
    const tx = this.db.transaction("queue", "readwrite");
    tx.objectStore("queue").put({ opId: op.op_id, seq, sealed } satisfies StoredOp);
    await done(tx);
  }

  async queued<T>(): Promise<T[]> {
    const rows = (await req(this.db.transaction("queue").objectStore("queue").index("seq").getAll())) as StoredOp[];
    return Promise.all(rows.map((r) => this.open_<T>(r.sealed)));
  }

  async queueSize(): Promise<number> {
    return req(this.db.transaction("queue").objectStore("queue").count());
  }

  async dequeue(opIds: string[]): Promise<void> {
    if (opIds.length === 0) return;
    const tx = this.db.transaction("queue", "readwrite");
    for (const id of opIds) tx.objectStore("queue").delete(id);
    await done(tx);
  }

  /** Everything except the encryption key. */
  async clear(): Promise<void> {
    const tx = this.db.transaction(["kv", "records", "queue"], "readwrite");
    tx.objectStore("records").clear();
    tx.objectStore("queue").clear();
    const kv = tx.objectStore("kv");
    kv.delete("owner");
    kv.delete(IDBKeyRange.bound("s:", "s;"));
    await done(tx);
  }
}

/** Sign-out: remove the database (key included) and every offline file of this origin. */
export async function wipeOfflineData(): Promise<void> {
  if (typeof indexedDB !== "undefined") {
    await new Promise<void>((resolve) => {
      const r = indexedDB.deleteDatabase(DB_NAME);
      r.onsuccess = r.onerror = r.onblocked = () => resolve();
    });
  }
  if (typeof caches !== "undefined") await caches.delete(FILES_CACHE);
}
