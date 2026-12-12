import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AITutorSection } from "@/components/tenant/AITutorSection";
import { parseEvents, type AIStatus } from "@/lib/ai";

// REM-012: the tutor's answer appears while it is written, and the saved answer replaces it.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const status: AIStatus = {
  enabled: true,
  configured: true,
  providers: [],
  tutor_available: true,
  reason: null,
  assistant_available: false,
  streaming: true,
};
const msg = (id: string, role: "user" | "assistant", content: string) => ({
  id,
  role,
  mode: "explain",
  content,
  citations: [],
  grounded: false,
  helpful: null,
  created_at: "2026-12-12T08:00:00Z",
});
const reply = { conversation_id: "c1", question: msg("m1", "user", "کسر چیست؟"), answer: msg("m2", "assistant", "کسر یعنی بخشی از یک کل.") };
const sse = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;

/** A response body that hands over the given chunks one by one, waiting for `gate` before the last. */
function streamOf(chunks: string[], gate: Promise<void>) {
  const enc = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    async start(c) {
      for (const [i, chunk] of chunks.entries()) {
        if (i === chunks.length - 1) await gate;
        c.enqueue(enc.encode(chunk));
      }
      c.close();
    },
  });
}

type Route = (path: string, method: string) => Response | undefined;
function api(route: Route, st: AIStatus = status): string[] {
  const seen: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input), "http://localhost").pathname;
    const method = init?.method ?? "GET";
    seen.push(`${method} ${path}`);
    if (path.endsWith("/ai/status")) return json(200, st);
    if (path.endsWith("/ai/media")) return json(403, { error: { code: "forbidden", message: "x" } });
    if (path.endsWith("/ai/conversations")) return json(200, []);
    if (path.endsWith("/ai/conversations/c1")) return json(200, { id: "c1", title: "کسر", subject_id: null, updated_at: reply.answer.created_at, messages: [reply.question, reply.answer] });
    return route(path, method) ?? json(404, { error: { code: "not_found", message: "x" } });
  });
  return seen;
}

async function ask() {
  render(<AITutorSection tenantId="t1" />);
  await userEvent.type(await screen.findByLabelText("پرسش شما"), "کسر چیست؟");
  await userEvent.click(screen.getByRole("button", { name: "بپرس" }));
}

afterEach(() => vi.restoreAllMocks());

describe("event stream parser", () => {
  it("splits events and keeps an unfinished one", () => {
    const { events, rest } = parseEvents(`${sse("start", { conversation_id: "c1" })}: keep-alive\n\n${sse("delta", { text: "سلا" })}event: delta\ndata: {"te`);
    expect(events).toEqual([
      { event: "start", conversation_id: "c1" },
      { event: "delta", text: "سلا" },
    ]);
    expect(rest).toBe('event: delta\ndata: {"te');
  });
});

describe("streamed tutor answers", () => {
  it("shows the answer while it is written, then the saved answer", async () => {
    let release = () => {};
    const gate = new Promise<void>((r) => (release = r));
    const seen = api((path, method) =>
      path.endsWith("/ai/tutor/stream") && method === "POST"
        ? new Response(streamOf([sse("start", { conversation_id: "c1" }), sse("delta", { text: "کسر یعنی " }), sse("done", { reply })], gate), {
            status: 200,
            headers: { "content-type": "text/event-stream" },
          })
        : undefined,
    );
    await ask();
    await waitFor(() => expect(screen.getByTestId("tutor-streaming").textContent).toBe("کسر یعنی "));
    expect(screen.getByTestId("tutor-streaming").closest("li")?.getAttribute("aria-busy")).toBe("true");
    release();
    expect(await screen.findByText("کسر یعنی بخشی از یک کل.")).toBeTruthy();
    expect(screen.queryByTestId("tutor-streaming")).toBeNull();
    expect(seen).not.toContain("POST /api/v1/tenants/t1/ai/tutor");
  });

  it("shows an error when the answer stops halfway", async () => {
    api((path) =>
      path.endsWith("/ai/tutor/stream")
        ? new Response(streamOf([sse("start", { conversation_id: "c1" }), sse("delta", { text: "نیمه" }), sse("error", { code: "ai_unavailable" })], Promise.resolve()), {
            status: 200,
          })
        : undefined,
    );
    await ask();
    expect(await screen.findByText("دستیار هوشمند اکنون در دسترس نیست. کمی بعد دوباره امتحان کنید.")).toBeTruthy();
    expect(screen.queryByTestId("tutor-streaming")).toBeNull();
    expect((screen.getByLabelText("پرسش شما") as HTMLTextAreaElement).value).toBe("کسر چیست؟"); // kept to ask again
  });

  it("asks the usual way when the server does not stream", async () => {
    const seen = api((path, method) => (path.endsWith("/ai/tutor") && method === "POST" ? json(200, reply) : undefined), { ...status, streaming: false });
    await ask();
    expect(await screen.findByText("کسر یعنی بخشی از یک کل.")).toBeTruthy();
    expect(seen.some((s) => s.endsWith("/ai/tutor/stream"))).toBe(false);
  });

  it("falls back when streaming was turned off after the page loaded", async () => {
    const seen = api((path, method) => (path.endsWith("/ai/tutor") && method === "POST" ? json(200, reply) : undefined));
    await ask();
    expect(await screen.findByText("کسر یعنی بخشی از یک کل.")).toBeTruthy();
    expect(seen.filter((s) => s.startsWith("POST"))).toEqual(["POST /api/v1/tenants/t1/ai/tutor/stream", "POST /api/v1/tenants/t1/ai/tutor"]);
  });
});
