/**
 * Taking an exam on a phone with a shaky network (ADR-0023).
 *
 * - Every change to an answer gets the next revision number for that question and is written
 *   to the device's storage before anything else, so closing the app or losing the network
 *   loses nothing. The server keeps the highest revision it has seen, so a late or repeated
 *   save never overwrites a newer answer (the same contract the web page uses).
 * - Waiting answers go out together; a network failure or a 5xx keeps them and tries again
 *   with backoff, and `online()` (called by the app when the connection returns) tries at once.
 * - The timer follows the server's clock, not the phone's: the remaining time is measured from
 *   the server time of the last answer with a monotonic clock, so changing the phone's clock
 *   neither adds nor removes time. When it reaches zero the attempt is handed in; if the phone
 *   is offline then, the server closes the attempt at its deadline anyway and the answers it
 *   already has count.
 */

import { ApiError, NetworkError, type Schemas, type Session } from "./session";

export type Paper = Schemas["MyAttemptOut"];
export type Response_ = Record<string, unknown> | null;

/** Durable key-value storage on the device (AsyncStorage on mobile; anything with these three). */
export interface KeyValueStore {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

export function memoryKeyValue(): KeyValueStore & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: async (k) => data.get(k) ?? null,
    setItem: async (k, v) => {
      data.set(k, v);
    },
    removeItem: async (k) => {
      data.delete(k);
    },
  };
}

type Saved = { response: Response_; revision: number };
type Stored = { answers: Record<string, Saved>; pending: Record<string, number>; deadline: string; skew: number };

export type SaveState = "idle" | "saving" | "saved" | "offline" | "closed" | "error";

export type ExamAttemptOptions = {
  session: Session;
  tenantId: string;
  store: KeyValueStore;
  /** A monotonic clock in milliseconds (performance.now on every platform we ship). */
  monotonic?: () => number;
  wallClock?: () => number;
  onChange?: (state: SaveState) => void;
  backoffMs?: (failures: number) => number;
};

const KEY = (attemptId: string) => `exam-attempt:${attemptId}`;

export class ExamAttempt {
  private answers: Record<string, Saved> = {};
  private pending: Record<string, number> = {};
  private deadline = 0;
  /** Server time at `anchorMono`; before the first answer of this run, wall clock + skew. */
  private anchorServer = 0;
  private anchorMono = 0;
  private skew = 0;
  private failures = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private inFlight: Promise<void> | null = null;
  state: SaveState = "idle";

  private constructor(
    readonly paper: Paper,
    private readonly o: ExamAttemptOptions,
  ) {}

  private get mono(): number {
    return (this.o.monotonic ?? (() => performance.now()))();
  }

  private get wall(): number {
    return (this.o.wallClock ?? Date.now)();
  }

  /**
   * Opens an attempt. With the network, the paper comes from the server and any answers this
   * device still holds are laid over it (a newer local revision wins) and sent. Without it, the
   * last paper this device saw is used.
   */
  static async open(o: ExamAttemptOptions, examId: string, attemptId: string): Promise<ExamAttempt> {
    const raw = await o.store.getItem(KEY(attemptId));
    const local = raw ? (JSON.parse(raw) as Stored & { paper: Paper }) : null;
    let paper: Paper;
    let fresh = true;
    try {
      const { data, response } = await o.session.api.GET("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}", {
        params: { path: { tenant_id: o.tenantId, exam_id: examId, attempt_id: attemptId } },
      });
      if (!data) throw new ApiError(response.status, "http_error", `HTTP ${response.status}`);
      paper = data;
    } catch (err) {
      if (!(err instanceof NetworkError) || !local) throw err;
      paper = local.paper;
      fresh = false;
    }
    const a = new ExamAttempt(paper, o);
    for (const q of paper.questions) a.answers[q.exam_question_id] = { response: q.response ?? null, revision: q.revision };
    if (local) {
      for (const [id, saved] of Object.entries(local.answers)) {
        if ((a.answers[id]?.revision ?? 0) < saved.revision) a.answers[id] = saved;
      }
      for (const [id, rev] of Object.entries(local.pending)) {
        if ((a.answers[id]?.revision ?? 0) <= rev) a.pending[id] = rev;
      }
    }
    a.deadline = Date.parse(paper.deadline_at);
    if (fresh) a.anchor(Date.parse(paper.server_time));
    else {
      a.skew = local?.skew ?? 0;
      a.anchorServer = a.wall + a.skew;
      a.anchorMono = a.mono;
    }
    await a.persist();
    if (paper.status !== "in_progress") a.set("closed");
    else if (Object.keys(a.pending).length) a.schedule(0);
    return a;
  }

  private anchor(serverTime: number): void {
    this.anchorServer = serverTime;
    this.anchorMono = this.mono;
    this.skew = serverTime - this.wall;
  }

  /** Milliseconds left by the server's clock. */
  remainingMs(): number {
    return this.deadline - (this.anchorServer + (this.mono - this.anchorMono));
  }

  response(examQuestionId: string): Response_ {
    return this.answers[examQuestionId]?.response ?? null;
  }

  get waiting(): number {
    return Object.keys(this.pending).length;
  }

  private set(state: SaveState): void {
    this.state = state;
    this.o.onChange?.(state);
  }

  private async persist(): Promise<void> {
    const stored: Stored & { paper: Paper } = {
      answers: this.answers,
      pending: this.pending,
      deadline: this.paper.deadline_at,
      skew: this.skew,
      paper: this.paper,
    };
    await this.o.store.setItem(KEY(this.paper.id), JSON.stringify(stored));
  }

  /** Records an answer on the device first, then sends it shortly after. */
  async answer(examQuestionId: string, response: Response_, delayMs = 800): Promise<void> {
    if (this.state === "closed") throw new ApiError(409, "attempt_closed", "This attempt is over");
    const revision = (this.answers[examQuestionId]?.revision ?? 0) + 1;
    this.answers[examQuestionId] = { response, revision };
    this.pending[examQuestionId] = revision;
    await this.persist();
    this.schedule(delayMs);
  }

  /** The app calls this when the connection comes back. */
  online(): void {
    if (this.waiting && this.state !== "closed") this.schedule(0);
  }

  private schedule(ms: number): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.flush();
    }, ms);
  }

  /** Sends what is waiting; resolves when this round is done (true: nothing left to send). */
  async flush(): Promise<boolean> {
    if (this.inFlight) await this.inFlight;
    const ids = Object.keys(this.pending);
    if (!ids.length || this.state === "closed") return !ids.length;
    const sent = ids.map((id) => ({ exam_question_id: id, response: this.answers[id]!.response, revision: this.answers[id]!.revision }));
    this.set("saving");
    let ok = false;
    this.inFlight = (async () => {
      try {
        const { data } = await this.o.session.api.PUT("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}/answers", {
          params: { path: { tenant_id: this.o.tenantId, exam_id: this.paper.exam_id, attempt_id: this.paper.id } },
          body: { answers: sent },
        });
        if (!data) return;
        this.anchor(Date.parse(data.server_time));
        this.deadline = Date.parse(data.deadline_at);
        // Accepted, or refused because the server already holds a newer one: either way done.
        for (const s of sent) if ((this.pending[s.exam_question_id] ?? 0) <= s.revision) delete this.pending[s.exam_question_id];
        this.failures = 0;
        ok = true;
        await this.persist();
        this.set(this.waiting ? "saving" : "saved");
        if (this.waiting) this.schedule(0);
      } catch (err) {
        if (err instanceof ApiError && err.code === "attempt_closed") {
          this.set("closed");
          return;
        }
        const retriable = err instanceof NetworkError || (err instanceof ApiError && err.status >= 500);
        this.failures += 1;
        this.set(err instanceof NetworkError ? "offline" : "error");
        if (retriable) this.schedule((this.o.backoffMs ?? ((n) => Math.min(30_000, 1000 * 2 ** (n - 1))))(this.failures));
      }
    })();
    await this.inFlight;
    this.inFlight = null;
    return ok && !this.waiting;
  }

  /** Hands the attempt in after sending what is left. */
  async finish(): Promise<Paper> {
    await this.flush();
    const { data, response } = await this.o.session.api.POST("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}/finish", {
      params: { path: { tenant_id: this.o.tenantId, exam_id: this.paper.exam_id, attempt_id: this.paper.id } },
    });
    if (!data) throw new ApiError(response.status, "http_error", `HTTP ${response.status}`);
    this.close();
    await this.o.store.removeItem(KEY(this.paper.id));
    return data;
  }

  close(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.set("closed");
  }
}
