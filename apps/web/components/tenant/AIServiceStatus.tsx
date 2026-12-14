"use client";

import { Bot, Radio, ShieldCheck } from "lucide-react";

import type { AIStatus } from "@/lib/ai";
import { tr } from "@/lib/i18n";

import { Badge } from "../ui";

/**
 * The AI service's state as the server reports it (`/ai/status`), shown above the tutor and the
 * assistant. Nothing here is guessed: each badge is one field of the answer. `available` is the
 * tool's own flag (tutor_available or assistant_available), since the service can be on while one
 * tool is closed to this person.
 */
export function AIServiceStatus({ status, available, showProviders = false }: { status: AIStatus; available: boolean; showProviders?: boolean }) {
  const external = status.providers.some((p) => p.usable && p.external);
  const usable = status.providers.filter((p) => p.usable).length;
  return (
    <ul aria-label={tr("وضعیت سرویس هوش مصنوعی", "AI service status")} className="flex flex-wrap items-center gap-1.5">
      <li>
        <Badge tone={available ? "success" : "warning"} dot>
          {available ? tr("در دسترس", "Available") : tr("در دسترس نیست", "Not available")}
        </Badge>
      </li>
      {available && status.streaming ? (
        <li>
          <Badge tone="info">
            <Radio aria-hidden="true" className="size-3.5" />
            {tr("پاسخ هم‌زمان", "Live answers")}
          </Badge>
        </li>
      ) : null}
      {showProviders && status.configured ? (
        <>
          <li>
            <Badge>
              <Bot aria-hidden="true" className="size-3.5" />
              {tr(`${usable.toLocaleString("fa-IR")} مدل فعال`, `${usable} active model${usable === 1 ? "" : "s"}`)}
            </Badge>
          </li>
          <li>
            <Badge tone={external ? "warning" : "neutral"}>
              <ShieldCheck aria-hidden="true" className="size-3.5" />
              {external ? tr("سرویس بیرونی", "External service") : tr("فقط سرویس داخلی", "In-house only")}
            </Badge>
          </li>
        </>
      ) : null}
    </ul>
  );
}
