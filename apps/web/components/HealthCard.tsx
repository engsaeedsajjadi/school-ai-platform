"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError, type Readiness } from "@/lib/api";
import { formatJalaliDateTime } from "@/lib/date";
import { localized, tr } from "@/lib/i18n";
import { messageFor } from "@/lib/messages";

import { Alert, Button, Card } from "./ui";

const checkLabels = localized({ database: "پایگاه داده", redis: "حافظه نهان (Redis)" }, { database: "Database", redis: "Cache (Redis)" });

export function HealthCard() {
  const [state, setState] = useState<
    { kind: "loading" } | { kind: "error"; message: string } | { kind: "ok"; data: Readiness; at: Date }
  >({ kind: "loading" });

  const fetchState = useCallback(
    () =>
      api.readiness().then(
        (data) => setState({ kind: "ok", data, at: new Date() }),
        (err: unknown) =>
          setState({ kind: "error", message: messageFor(err instanceof ApiError ? err.code : "internal_error") }),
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
      title={tr("سلامت سامانه", "System health")}
      actions={
        <Button variant="ghost" onClick={() => void load()} busy={state.kind === "loading"}>
          {tr("بررسی دوباره", "Check again")}
        </Button>
      }
    >
      {state.kind === "loading" ? <p className="text-sm text-text-muted">{tr("در حال بررسی…", "Checking…")}</p> : null}
      {state.kind === "error" ? <Alert>{state.message}</Alert> : null}
      {state.kind === "ok" ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm">
            {tr("وضعیت کلی:", "Overall status:")}{" "}
            <strong className={state.data.status === "ready" ? "text-success" : "text-danger"}>
              {state.data.status === "ready" ? tr("آماده", "Ready") : tr("ناآماده", "Not ready")}
            </strong>
          </p>
          <ul className="flex flex-col gap-1.5 text-sm">
            {Object.entries(state.data.checks).map(([name, status]) => (
              <li key={name} className="flex items-center justify-between rounded-[var(--radius-sm)] bg-surface-muted px-3 py-2">
                <span>{checkLabels[name] ?? name}</span>
                <span className={status === "ok" ? "text-success" : "text-danger"}>
                  {status === "ok" ? tr("سالم", "OK") : tr("خطا", "Error")}
                </span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-text-muted">
            {tr("آخرین بررسی:", "Last checked:")} {formatJalaliDateTime(state.at)} · {tr("نسخه", "version")}{" "}
            <span dir="ltr">{state.data.version}</span>
          </p>
        </div>
      ) : null}
    </Card>
  );
}
