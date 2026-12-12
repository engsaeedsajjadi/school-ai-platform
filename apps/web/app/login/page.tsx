"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";
import { PreferencesMenu } from "@/components/PreferencesMenu";
import { tr } from "@/lib/i18n";

export default function LoginPage() {
  const { status, signIn, completeMfa } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") router.replace("/");
  }, [status, router]);

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-4 py-10">
      <div className="flex justify-end">
        <PreferencesMenu />
      </div>
      <div>
        <p className="text-sm font-semibold text-accent">{tr("پلتفرم هوشمند مدرسه", "School AI Platform")}</p>
        <h1 className="mt-1 text-2xl font-extrabold">{tr("ورود به حساب", "Sign in to your account")}</h1>
        <p className="mt-2 text-sm text-text-muted">{tr("با ایمیل و رمز عبوری که مدرسه برای شما ساخته است وارد شوید.", "Sign in with the email and password your school created for you.")}</p>
      </div>
      <div className="rounded-[var(--radius-lg)] border border-border bg-surface p-6 shadow-[var(--shadow-card)]">
        {status === "loading" ? (
          <p className="text-sm text-text-muted" role="status">
            {tr("در حال بررسی نشست…", "Checking your session…")}
          </p>
        ) : (
          <LoginForm onSubmit={signIn} onVerifyCode={completeMfa} />
        )}
      </div>
      <p className="text-xs text-text-muted">
        {tr("بازیابی رمز عبور هنوز فعال نشده است؛ در صورت فراموشی با مدیر مدرسه تماس بگیرید.", "Password recovery is not available yet; if you forget your password, contact your school admin.")}
      </p>
      <p className="text-sm text-text-muted">
        {tr("مدرسه شما هنوز عضو نیست؟", "Is your school not on the platform yet?")}{" "}
        <Link href="/welcome" className="font-semibold text-primary underline">
          {tr("آشنایی با سامانه", "See what it offers")}
        </Link>
      </p>
    </main>
  );
}
