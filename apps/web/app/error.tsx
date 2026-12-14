"use client";

import { Button } from "@/components/ui";
import { tr } from "@/lib/i18n";

/** Shown when a page fails to render. The details stay in the console, not on the screen. */
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-4 py-10">
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-extrabold">{tr("مشکلی پیش آمد", "Something went wrong")}</h1>
        <p className="text-sm text-text-muted">
          {tr("این صفحه درست نمایش داده نشد. دوباره تلاش کنید؛ اگر تکرار شد، به پشتیبانی خبر دهید.", "This page could not be shown. Try again; if it keeps happening, tell support.")}
        </p>
      </div>
      <div>
        <Button onClick={reset}>{tr("تلاش دوباره", "Try again")}</Button>
      </div>
    </main>
  );
}
