"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ai, type MediaStatus } from "@/lib/ai";
import { tr } from "@/lib/i18n";

import { Button } from "../ui";
import { errorText } from "./shared";

/** Longest voice question, in seconds; the recorder stops by itself. */
export const MAX_RECORDING_SECONDS = 60;

export function useMediaStatus(tenantId: string): MediaStatus | null {
  const [status, setStatus] = useState<MediaStatus | null>(null);
  useEffect(() => {
    let live = true;
    ai.media(tenantId).then(
      (s) => live && setStatus(s),
      () => live && setStatus(null),
    );
    return () => {
      live = false;
    };
  }, [tenantId]);
  return status;
}

type OnError = (text: string) => void;

/**
 * Photograph or pick a page and put its text in the question (REM-007). The image is read on
 * the server and not kept.
 */
export function ImageToText({ tenantId, onText, onError }: { tenantId: string; onText: (t: string) => void; onError: OnError }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        data-testid="ocr-input"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          setBusy(true);
          try {
            const r = await ai.ocr(tenantId, file);
            if (r.text) onText(r.text);
            else onError(tr("متنی در تصویر پیدا نشد.", "No text was found in the image."));
          } catch (err) {
            onError(errorText(err));
          } finally {
            setBusy(false);
          }
        }}
      />
      <Button type="button" variant="ghost" busy={busy} onClick={() => input.current?.click()}>
        {tr("متن از تصویر (آزمایشی)", "Text from a photo (experimental)")}
      </Button>
    </>
  );
}

/** Ask by voice: record, then the server turns it into text in the question box. */
export function VoiceInput({ tenantId, onText, onError }: { tenantId: string; onText: (t: string) => void; onError: OnError }) {
  const [state, setState] = useState<"idle" | "recording" | "sending">("idle");
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);

  const stop = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);
  useEffect(() => stop, [stop]);

  async function start() {
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      onError(tr("این مرورگر ضبط صدا را پشتیبانی نمی‌کند.", "This browser cannot record audio."));
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      onError(tr("دسترسی به میکروفون داده نشد.", "Microphone access was not given."));
      return;
    }
    const chunks: Blob[] = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      setState("sending");
      try {
        const r = await ai.transcribe(tenantId, new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
        if (r.text) onText(r.text);
        else onError(tr("صدایی شنیده نشد.", "Nothing was heard."));
      } catch (err) {
        onError(errorText(err));
      } finally {
        setState("idle");
      }
    };
    recorder.current = rec;
    rec.start();
    setState("recording");
    timer.current = window.setTimeout(stop, MAX_RECORDING_SECONDS * 1000);
  }

  return (
    <Button type="button" variant="ghost" busy={state === "sending"} aria-pressed={state === "recording"} onClick={() => (state === "recording" ? stop() : void start())}>
      {state === "recording" ? tr("پایان ضبط", "Stop recording") : tr("پرسش با صدا", "Ask by voice")}
    </Button>
  );
}

/** Read a text aloud through the server's voice. */
export function ListenButton({ tenantId, text, onError }: { tenantId: string; text: string; onError: OnError }) {
  const [busy, setBusy] = useState(false);
  const [playing, setPlaying] = useState<HTMLAudioElement | null>(null);
  useEffect(() => () => playing?.pause(), [playing]);
  return (
    <Button
      type="button"
      variant="ghost"
      busy={busy}
      aria-pressed={playing !== null}
      onClick={async () => {
        if (playing) {
          playing.pause();
          setPlaying(null);
          return;
        }
        setBusy(true);
        try {
          const blob = await ai.speech(tenantId, text);
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          const done = () => {
            URL.revokeObjectURL(url);
            setPlaying(null);
          };
          audio.onended = done;
          audio.onerror = done;
          setPlaying(audio);
          await audio.play();
        } catch (err) {
          setPlaying(null);
          onError(errorText(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      {playing ? tr("توقف", "Stop") : tr("شنیدن", "Listen")}
    </Button>
  );
}
