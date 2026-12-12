"use client";

import { AuthFrame, ForgotPasswordForm } from "@/components/PasswordReset";
import { tr } from "@/lib/i18n";

/** Public: ask for a password reset link by e-mail (REM-014). */
export default function ForgotPasswordPage() {
  return (
    <AuthFrame title={tr("بازیابی رمز عبور", "Reset your password")} intro={tr("ایمیل حساب خود را بنویسید تا پیوند تعیین رمز تازه برایتان فرستاده شود.", "Enter your account email and we'll send you a link to choose a new password.")}>
      <ForgotPasswordForm />
    </AuthFrame>
  );
}
