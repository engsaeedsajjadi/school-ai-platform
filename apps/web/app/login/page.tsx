"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/components/AuthProvider";
import { LoginForm } from "@/components/LoginForm";

export default function LoginPage() {
  const { status, signIn, completeMfa } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") router.replace("/");
  }, [status, router]);

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-4 py-10">
      <div>
        <p className="text-sm font-semibold text-accent">پلتفرم هوشمند مدرسه</p>
        <h1 className="mt-1 text-2xl font-extrabold">ورود به حساب</h1>
        <p className="mt-2 text-sm text-text-muted">با ایمیل و رمز عبوری که مدرسه برای شما ساخته است وارد شوید.</p>
      </div>
      <div className="rounded-[var(--radius-lg)] border border-border bg-surface p-6 shadow-[var(--shadow-card)]">
        {status === "loading" ? (
          <p className="text-sm text-text-muted" role="status">
            در حال بررسی نشست…
          </p>
        ) : (
          <LoginForm onSubmit={signIn} onVerifyCode={completeMfa} />
        )}
      </div>
      <p className="text-xs text-text-muted">
        بازیابی رمز عبور هنوز فعال نشده است؛ در صورت فراموشی با مدیر مدرسه تماس بگیرید.
      </p>
    </main>
  );
}
