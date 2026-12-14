import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AITutorSection } from "@/components/tenant/AITutorSection";
import type { AIStatus, MediaStatus } from "@/lib/ai";

// REM-007: a photo or a voice question becomes text in the tutor's box, and answers can be heard.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const open: AIStatus = {
  enabled: true,
  configured: true,
  providers: [{ slot: "primary", provider: "openai", model: "qwen2.5", external: false, usable: true }],
  tutor_available: true,
  reason: null,
  assistant_available: false,
};
const all: MediaStatus = { ocr: true, stt: true, tts: true, max_mb: 10, tts_max_chars: 20 };
const answer = {
  id: "m2",
  role: "assistant",
  mode: "explain",
  content: "فتوسنتز فرایند ساخت غذا در گیاه است و نور خورشید لازم دارد.",
  citations: [],
  grounded: false,
  helpful: null,
  created_at: "2026-12-11T08:00:00Z",
};

type Call = { path: string; method: string; body: BodyInit | null | undefined };
function api(media: MediaStatus | null, extra: (path: string, method: string, body: BodyInit | null | undefined) => Response | undefined = () => undefined): Call[] {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = new URL(String(input), "http://localhost").pathname;
    const method = init?.method ?? "GET";
    calls.push({ path, method, body: init?.body });
    if (path.endsWith("/ai/status")) return json(200, open);
    if (path.endsWith("/ai/media")) return media ? json(200, media) : json(403, { error: { code: "forbidden", message: "x" } });
    if (path.endsWith("/ai/conversations")) return json(200, []);
    return extra(path, method, init?.body) ?? json(404, { error: { code: "not_found", message: "x" } });
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("tutor with photos and voice", () => {
  it("offers nothing extra when no engine is set up", async () => {
    api({ ...all, ocr: false, stt: false, tts: false });
    render(<AITutorSection tenantId="t1" />);
    expect(await screen.findByRole("button", { name: "بپرس" })).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("button", { name: "متن از تصویر (آزمایشی)" })).toBeNull());
    expect(screen.queryByRole("button", { name: "پرسش با صدا" })).toBeNull();
  });

  it("puts the text read from a photo into the question", async () => {
    const calls = api(all, (path, method) => (path.endsWith("/ai/ocr") && method === "POST" ? json(200, { text: "مساحت دایره چیست؟", request_id: "r1", provider: "tesseract" }) : undefined));
    const { container } = render(<AITutorSection tenantId="t1" />);
    await screen.findByRole("button", { name: "متن از تصویر (آزمایشی)" });
    const input = screen.getByTestId("ocr-input") as HTMLInputElement;
    expect(input.accept).toBe("image/png,image/jpeg,image/webp");
    fireEvent.change(input, { target: { files: [new File([new Uint8Array([137, 80, 78, 71])], "page.png", { type: "image/png" })] } });
    await waitFor(() => expect((screen.getByLabelText("پرسش شما") as HTMLTextAreaElement).value).toBe("مساحت دایره چیست؟"));
    const sent = calls.find((c) => c.path === "/api/v1/tenants/t1/ai/ocr");
    expect(sent?.body).toBeInstanceOf(FormData);
    expect(((sent?.body as FormData).get("file") as File).size).toBe(4);
    expect((await axe.run(container)).violations).toEqual([]);
  });

  describe("voice", () => {
    let stopped = 0;
    beforeEach(() => {
      stopped = 0;
      const track = { stop: () => stopped++ };
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [track] })) },
      });
      class FakeRecorder {
        state = "inactive";
        mimeType = "audio/webm";
        ondataavailable: ((e: { data: Blob }) => void) | null = null;
        onstop: (() => void) | null = null;
        start() {
          this.state = "recording";
        }
        stop() {
          this.state = "inactive";
          this.ondataavailable?.({ data: new Blob(["voice-bytes"], { type: "audio/webm" }) });
          this.onstop?.();
        }
      }
      vi.stubGlobal("MediaRecorder", FakeRecorder);
    });
    afterEach(() => vi.unstubAllGlobals());

    it("records, stops, and the server's transcript lands in the question", async () => {
      const calls = api(all, (path) => (path.endsWith("/ai/transcribe") ? json(200, { text: "جمع کسرها را توضیح بده", request_id: "r2", provider: "openai" }) : undefined));
      render(<AITutorSection tenantId="t1" />);
      await userEvent.type(await screen.findByLabelText("پرسش شما"), "سلام");
      await userEvent.click(await screen.findByRole("button", { name: "پرسش با صدا" }));
      const stop = await screen.findByRole("button", { name: "پایان ضبط" });
      expect(stop.getAttribute("aria-pressed")).toBe("true");
      await userEvent.click(stop);
      await waitFor(() => expect((screen.getByLabelText("پرسش شما") as HTMLTextAreaElement).value).toBe("سلام\nجمع کسرها را توضیح بده"));
      expect(stopped).toBe(1); // the microphone is released
      const form = calls.find((c) => c.path.endsWith("/ai/transcribe"))?.body as FormData;
      expect(form.get("language")).toBe("fa");
      expect(((form.get("file") as File).type)).toBe("audio/webm");
    });

    it("says so when the microphone is refused", async () => {
      api(all);
      (navigator.mediaDevices.getUserMedia as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error("denied"));
      render(<AITutorSection tenantId="t1" />);
      await userEvent.click(await screen.findByRole("button", { name: "پرسش با صدا" }));
      expect(await screen.findByText("دسترسی به میکروفون داده نشد.")).toBeTruthy();
    });
  });

  it("reads an answer aloud, at most the server's length", async () => {
    const play = vi.fn(async () => undefined);
    vi.spyOn(window.HTMLMediaElement.prototype, "play").mockImplementation(play);
    vi.spyOn(window.HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
    URL.createObjectURL = vi.fn(() => "blob:voice");
    URL.revokeObjectURL = vi.fn();
    const calls = api(all, (path, method) => {
      if (path.endsWith("/ai/tutor") && method === "POST")
        return json(200, { conversation_id: "c1", question: { ...answer, id: "m1", role: "user", content: "فتوسنتز؟" }, answer });
      if (path.endsWith("/ai/conversations/c1")) return json(200, { id: "c1", title: "فتوسنتز؟", subject_id: null, updated_at: answer.created_at, messages: [answer] });
      if (path.endsWith("/ai/speech")) return new Response(new Uint8Array([82, 73, 70, 70]), { status: 200, headers: { "content-type": "audio/wav" } });
      return undefined;
    });
    render(<AITutorSection tenantId="t1" />);
    await userEvent.type(await screen.findByLabelText("پرسش شما"), "فتوسنتز؟");
    await userEvent.click(screen.getByRole("button", { name: "بپرس" }));
    await userEvent.click(await screen.findByRole("button", { name: "شنیدن" }));
    await waitFor(() => expect(play).toHaveBeenCalled());
    const body = JSON.parse(String(calls.find((c) => c.path.endsWith("/ai/speech"))?.body));
    expect(body).toEqual({ text: answer.content.slice(0, 20), language: "fa" });
    expect(screen.getByRole("button", { name: "توقف" }).getAttribute("aria-pressed")).toBe("true");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "توقف" })));
    expect(screen.getByRole("button", { name: "شنیدن" })).toBeTruthy();
  });
});
