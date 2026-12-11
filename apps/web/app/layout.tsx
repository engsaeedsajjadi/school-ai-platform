import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { AuthProvider } from "@/components/AuthProvider";
import { PreferencesProvider } from "@/components/PreferencesProvider";
import { ServiceWorker } from "@/components/ServiceWorker";
import { bootScript } from "@/lib/i18n";

import "./globals.css";

export const metadata: Metadata = {
  title: "پلتفرم هوشمند مدرسه",
  description: "School AI Platform",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    // The boot script may set lang, dir and data-theme before React hydrates.
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: bootScript }} />
      </head>
      <body className="min-h-dvh antialiased">
        <AuthProvider>
          <PreferencesProvider>{children}</PreferencesProvider>
          <ServiceWorker />
        </AuthProvider>
      </body>
    </html>
  );
}
