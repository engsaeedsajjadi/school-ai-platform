"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Building2, LayoutDashboard, Loader2, ShieldCheck } from "lucide-react";

import type { User } from "@/lib/api";
import { tr } from "@/lib/i18n";

import { useAuth } from "./AuthProvider";
import { Drawer } from "./ds/overlay";
import { ToastProvider } from "./ds/toast";
import { PasswordCard } from "./PasswordCard";
import { CommandPalette } from "./shell/CommandPalette";
import { ShellProvider, useChrome, type NavItem } from "./shell/context";
import { Header } from "./shell/Header";
import { Brand, Sidebar, SidebarNav } from "./shell/Sidebar";
import { Button } from "./ui";

/** Pages every signed-in user can open, from their own account: never a link they lack access to. */
export function globalNav(user: User): NavItem[] {
  const items: NavItem[] = [
    { key: "home", label: tr("پیشخوان", "Dashboard"), href: "/", icon: <LayoutDashboard />, keywords: "dashboard home" },
  ];
  const seen = new Set<string>();
  for (const m of user.memberships) {
    if (seen.has(m.tenant_id)) continue;
    seen.add(m.tenant_id);
    // A full page load: the workspace sets its own Permissions-Policy (microphone, camera).
    items.push({ key: `t-${m.tenant_id}`, label: m.tenant_name, href: `/t/${m.tenant_id}`, icon: <Building2 />, fullLoad: true, keywords: "school workspace" });
  }
  if (user.permissions.includes("platform.billing.read"))
    items.push({ key: "admin", label: tr("مدیریت پلتفرم", "Platform admin"), href: "/admin", icon: <ShieldCheck />, keywords: "admin billing plans" });
  return items;
}

/** Signed-in page frame: sends anonymous visitors to /login and renders the sidebar and header. */
export function AppShell({ children }: { children: (user: User) => ReactNode }) {
  const { status, user, retry } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);

  if (status === "unavailable") {
    return (
      <main className="grid min-h-dvh place-items-center px-4">
        <div className="flex max-w-sm flex-col items-center gap-4 text-center" role="alert">
          <p className="text-body-sm">{tr("ارتباط با سرور برقرار نشد. ممکن است نشست شما هنوز معتبر باشد؛ دوباره تلاش کنید.", "Could not reach the server. Your session may still be valid; try again.")}</p>
          <Button onClick={retry}>{tr("تلاش دوباره", "Try again")}</Button>
        </div>
      </main>
    );
  }

  if (status !== "authenticated") {
    return (
      <main className="grid min-h-dvh place-items-center" role="status">
        <p className="flex items-center gap-2 text-body-sm text-text-muted">
          <Loader2 aria-hidden="true" className="size-4 animate-spin" />
          {tr("در حال بارگذاری…", "Loading…")}
        </p>
      </main>
    );
  }

  return (
    <ShellProvider>
      <ToastProvider closeLabel={tr("بستن", "Close")}>
        <Frame user={user}>{children}</Frame>
      </ToastProvider>
    </ShellProvider>
  );
}

function Frame({ user, children }: { user: User; children: (user: User) => ReactNode }) {
  const { signOut, updateUser } = useAuth();
  const chrome = useChrome();
  const [leaving, setLeaving] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const pathname = usePathname();
  const all = useMemo(() => globalNav(user), [user]);
  // The dashboard itself lists the organizations and platform admin as its content, so its
  // sidebar does not repeat those links (two links to one place with one name confuse a screen
  // reader's link list). Quick access still offers every page.
  const global = useMemo(() => (pathname === "/" ? all.filter((i) => i.key === "home") : all), [all, pathname]);
  const groups = useMemo(() => chrome.groups ?? [], [chrome.groups]);
  const closeDrawer = useCallback(() => setDrawer(false), []);
  const closePalette = useCallback(() => setPalette(false), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const mustChange = user.must_change_password;
  return (
    <div data-app-shell className="flex min-h-dvh">
      <a
        href="#content"
        className="sr-only z-50 rounded-[var(--radius-md)] bg-primary px-4 py-2 text-on-primary focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {tr("رفتن به محتوای اصلی", "Skip to main content")}
      </a>
      {mustChange ? null : <Sidebar global={global} groups={groups} context={chrome.context} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          user={user}
          chrome={mustChange ? {} : chrome}
          onMenu={() => setDrawer(true)}
          onSearch={() => setPalette(true)}
          leaving={leaving}
          onSignOut={async () => {
            setLeaving(true);
            await signOut();
          }}
        />
        <div id="content" tabIndex={-1} className="min-w-0 flex-1 outline-none">
          {mustChange ? (
            // The API refuses everything else until a temporary password is replaced.
            <main className="mx-auto max-w-md px-4 py-8">
              <PasswordCard required onUserChange={updateUser} />
            </main>
          ) : (
            children(user)
          )}
        </div>
      </div>
      {mustChange ? null : (
        <>
          <Drawer open={drawer} onClose={closeDrawer} title={tr("منو", "Menu")} closeLabel={tr("بستن منو", "Close menu")} tone="sidebar">
            <div className="px-3 pb-3">
              <Brand />
            </div>
            <SidebarNav global={global} groups={groups} context={chrome.context} onNavigate={closeDrawer} />
          </Drawer>
          <CommandPalette open={palette} onClose={closePalette} global={all} groups={groups} />
        </>
      )}
    </div>
  );
}
