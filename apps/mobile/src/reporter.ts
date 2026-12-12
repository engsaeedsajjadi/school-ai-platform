/** The app's one crash reporter, told which server and screen are current by the root layout. */
import { CrashReporter } from "./crash";
import { kv } from "./storage";

const current = { server: null as string | null, screen: "/" };

export function setReportContext(next: { server?: string | null; screen?: string }): void {
  if (next.server !== undefined) current.server = next.server;
  if (next.screen !== undefined) current.screen = next.screen;
}

export const currentScreen = (): string => current.screen;
export const crashReporter = new CrashReporter(kv, () => current.server);
