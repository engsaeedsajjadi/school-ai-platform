// Sentences for the codes set_server returns (src-tauri/src/origin.rs). Kept apart from
// setup.js so node --test can check them without a window.

export const MESSAGES = {
  empty: "نشانی مدرسه را وارد کنید.",
  not_a_url: "این نشانی درست نیست. نمونه: school.example.ir",
  insecure_scheme: "فقط نشانی امن با https پذیرفته می‌شود.",
  has_credentials: "نام کاربری یا رمز را در نشانی ننویسید؛ پس از باز شدن مدرسه وارد شوید.",
  no_host: "این نشانی درست نیست. نمونه: school.example.ir",
  save_failed: "ذخیره نشانی ممکن نشد. برنامه را دوباره باز کنید.",
  navigate_failed: "باز کردن مدرسه ممکن نشد. دوباره امتحان کنید.",
  unreachable: "به این نشانی دسترسی نیست. اتصال اینترنت و نشانی را بررسی کنید.",
};

export function messageFor(code) {
  return MESSAGES[code] ?? MESSAGES.navigate_failed;
}

/** Same rule as origin.rs, only to pick the address to probe before asking the app to save it. */
export function probeTarget(input) {
  const text = String(input ?? "").trim();
  if (!text) return null;
  const withScheme = text.includes("://") ? text : `https://${text}`;
  try {
    return new URL(withScheme).origin + "/";
  } catch {
    return null;
  }
}

/**
 * Whether anything answers at the address. no-cors gives no body, only "it answered"; a
 * network failure, a bad certificate or a timeout rejects.
 */
export async function reachable(url, fetchImpl = globalThis.fetch, timeoutMs = 8000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    await fetchImpl(url, {
      mode: "no-cors",
      cache: "no-store",
      credentials: "omit",
      redirect: "follow",
      signal: controller.signal,
    });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
