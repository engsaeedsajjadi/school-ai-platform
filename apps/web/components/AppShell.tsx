"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import type { User } from "@/lib/api";
import { tr } from "@/lib/i18n";

import { useAuth } from "./AuthProvider";
import { PasswordCard } from "./PasswordCard";
import { PreferencesMenu } from "./PreferencesMenu";
import { Button } from "./ui";

/** Signed-in page frame: sends anonymous visitors to /login and renders the shared header. */
export function AppShell({ children }: { children: (user: User) => ReactNode }) {
  const { status, user, signOut, retry, updateUser } = useAuth();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);

  if (status === "unavailable") {
    return (
      <main className="grid min-h-dvh place-items-center px-4">
        <div className="flex max-w-sm flex-col items-center gap-4 text-center" role="alert">
          <p className="text-sm">{tr("ارتباط با سرور برقرار نشد. ممکن است نشست شما هنوز معتبر باشد؛ دوباره تلاش کنید.", "Could not reach the server. Your session may still be valid; try again.")}</p>
          <Button onClick={retry}>{tr("تلاش دوباره", "Try again")}</Button>
        </div>
      </main>
    );
  }

  if (status !== "authenticated") {
    return (
      <main className="grid min-h-dvh place-items-center" role="status">
        <p className="text-sm text-text-muted">{tr("در حال بارگذاری…", "Loading…")}</p>
      </main>
    );
  }

  return (
    <div className="min-h-dvh">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link href="/" className="block">
            <span className="block text-xs font-semibold text-accent">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</span>
            <span className="block text-sm font-bold">{user.display_name}</span>
          </Link>
          <div className="flex flex-wrap items-center justify-end gap-2">
          <PreferencesMenu />
          <Button
            variant="ghost"
            busy={leaving}
            onClick={async () => {
              setLeaving(true);
              await signOut();
            }}
          >
            {tr("خروج", "Sign out")}
          </Button>
          </div>
        </div>
      </header>
      {user.must_change_password ? (
        // The API refuses everything else until a temporary password is replaced.
        <main className="mx-auto max-w-md px-4 py-8">
          <PasswordCard required onUserChange={updateUser} />
        </main>
      ) : (
        children(user)
      )}
    </div>
  );
}
