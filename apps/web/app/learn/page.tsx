"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { LearnerApp } from "@/components/learn/LearnerApp";
import { PreferencesMenu } from "@/components/PreferencesMenu";
import { Button } from "@/components/ui";
import type { User } from "@/lib/api";
import { tr } from "@/lib/i18n";
import { SyncEngine } from "@/lib/offline/engine";

const LEARNER_ROLES = new Set(["student", "teacher"]);

type State =
  | { kind: "loading" }
  | { kind: "ready"; engine: SyncEngine; online: boolean; name: string }
  | { kind: "empty"; online: boolean }
  | { kind: "no-tenant" };

function chooseTenant(user: User, wanted: string | null, stored: string | null): string | null {
  const tenants = user.memberships.filter((m) => LEARNER_ROLES.has(m.role)).map((m) => m.tenant_id);
  if (wanted && user.memberships.some((m) => m.tenant_id === wanted)) return wanted;
  if (stored && tenants.includes(stored)) return stored;
  return tenants[0] ?? null;
}

/**
 * The offline library (/learn). It works without a session: with one it syncs, without one
 * (no network) it shows the device's encrypted copy, if there is one and it has not expired.
 */
export default function LearnPage() {
  const { status, user, retry } = useAuth();
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    let engine: SyncEngine | null = null;
    void (async () => {
      if (status === "loading") return;
      if (status === "anonymous" && navigator.onLine) {
        // Signed out, or the session ended: the copy stays encrypted until this user returns.
        router.replace("/login");
        return;
      }
      if (status === "authenticated") {
        const wanted = new URLSearchParams(window.location.search).get("tenant");
        const existing = await SyncEngine.resume();
        const stored = existing ? (await existing.store.getOwner())?.tenantId ?? null : null;
        existing?.close();
        const tenantId = chooseTenant(user, wanted, stored);
        if (!tenantId) {
          if (!cancelled) setState({ kind: "no-tenant" });
          return;
        }
        engine = await SyncEngine.start({ userId: user.id, tenantId, displayName: user.display_name });
        if (!cancelled) setState({ kind: "ready", engine, online: true, name: user.display_name });
        return;
      }
      // No server (offline): the device's copy, if any.
      engine = await SyncEngine.resume();
      if (cancelled) return;
      if (!engine) {
        setState({ kind: "empty", online: false });
        return;
      }
      const owner = await engine.store.getOwner();
      if (!cancelled) setState({ kind: "ready", engine, online: false, name: owner?.displayName ?? "" });
    })();
    return () => {
      cancelled = true;
      engine?.close();
    };
  }, [status, user, router]);

  // Back online: try to restore the session, which starts a sync.
  useEffect(() => {
    if (status === "authenticated") return;
    const onOnline = () => retry();
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [status, retry]);

  return (
    <div className="min-h-dvh">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <div>
            <span className="block text-xs font-semibold text-accent">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</span>
            <span className="block text-sm font-bold">{state.kind === "ready" ? state.name : ""}</span>
          </div>
          <div className="flex items-center gap-2">
            <PreferencesMenu />
            {status === "authenticated" ? (
              <Link href="/" className="text-sm text-accent underline">
                {tr("پیشخوان", "Dashboard")}
              </Link>
            ) : null}
          </div>
        </div>
      </header>
      <main className="mx-auto flex max-w-5xl flex-col gap-5 px-4 py-6">
        <h1 className="text-xl font-extrabold">{tr("یادگیری من", "My learning")}</h1>
        {state.kind === "loading" ? (
          <p className="text-sm text-text-muted" role="status">
            {tr("در حال بارگذاری…", "Loading…")}
          </p>
        ) : state.kind === "no-tenant" ? (
          <p className="text-sm text-text-muted">
            {tr("شما در هیچ کلاسی دانش‌آموز یا معلم نیستید.", "You are not a student or teacher in any class.")}
          </p>
        ) : state.kind === "empty" ? (
          <div className="flex flex-col items-start gap-3" role="alert">
            <p className="text-sm">
              {tr(
                "اتصال برقرار نیست و هنوز محتوایی روی این دستگاه ذخیره نشده است. پس از اتصال، یک بار وارد شوید.",
                "You are offline and nothing is stored on this device yet. Sign in once while online.",
              )}
            </p>
            <Button onClick={retry}>{tr("تلاش دوباره", "Try again")}</Button>
          </div>
        ) : (
          <>
            {!state.online ? (
              <p className="rounded-[var(--radius-md)] bg-surface-muted px-3 py-2 text-sm" role="status">
                {tr(
                  "حالت آفلاین: محتوای ذخیره‌شده را می‌بینید و فعالیت‌های شما پس از اتصال ارسال می‌شود.",
                  "Offline: you see what this device kept, and your activity is sent once you are back online.",
                )}
              </p>
            ) : null}
            <LearnerApp key={`${state.engine.tenantId}-${state.online}`} engine={state.engine} online={state.online} />
          </>
        )}
      </main>
    </div>
  );
}
