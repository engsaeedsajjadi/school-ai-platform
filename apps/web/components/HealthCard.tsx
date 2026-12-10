"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError, type Readiness } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Card } from "./ui";

const checkLabels: Record<string, string> = {
  database: "پایگاه داده",
  redis: "حافظه نهان (Redis)",
};

export function HealthCard() {
  const [state, setState] = useState<
    | { kind: "loading" }
    | { kind: "error"; message: string }
    | { kind: "ok"; data: Readiness; at: Date }
  >({ kind: "loading" });

  const fetchState = useCallback(
    () =>
      api.readiness().then(
        (data) => setState({ kind: "ok", data, at: new Date() }),
        (err: unknown) =>
          setState({
            kind: "error",
            message: messageFor(
              err instanceof ApiError ? err.code : "internal_error",
            ),
          }),
      ),
    [],
  );

  const load = useCallback(() => {
    setState({ kind: "loading" });
    return fetchState();
  }, [fetchState]);

  useEffect(() => {
    void fetchState();
  }, [fetchState]);

  return (
    <Card
      title="سلامت سامانه"
      actions={
        <Button
          variant="ghost"
          onClick={() => void load()}
          busy={state.kind === "loading"}
        >
          بررسی دوباره
        </Button>
      }
    >
      {state.kind === "loading" ? (
        <p className="text-sm text-text-muted">در حال بررسی…</p>
      ) : null}
      {state.kind === "error" ? <Alert>{state.message}</Alert> : null}
      {state.kind === "ok" ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm">
            وضعیت کلی:{" "}
            <strong
              className={
                state.data.status === "ready" ? "text-success" : "text-danger"
              }
            >
              {state.data.status === "ready" ? "آماده" : "ناآماده"}
            </strong>
          </p>
          <ul className="flex flex-col gap-1.5 text-sm">
            {Object.entries(state.data.checks).map(([name, status]) => (
              <li
                key={name}
                className="flex items-center justify-between rounded-[var(--radius-sm)] bg-surface-muted px-3 py-2"
              >
                <span>{checkLabels[name] ?? name}</span>
                <span
                  className={status === "ok" ? "text-success" : "text-danger"}
                >
                  {status === "ok" ? "سالم" : "خطا"}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-text-muted">
            آخرین بررسی: {formatJalaliDateTime(state.at)} · نسخه{" "}
            <span dir="ltr">{state.data.version}</span>
          </p>
        </div>
      ) : null}
    </Card>
  );
}
