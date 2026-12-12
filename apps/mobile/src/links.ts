/**
 * Notification links are web paths such as /t/<tenant>#my-exams. This turns one into a screen
 * of the app, so a tapped push opens the right place. Anything unknown opens the inbox; a link
 * never leaves the app.
 */
const SECTIONS: Record<string, string> = {
  "my-assignments": "/assignments",
  "my-exams": "/exams",
  "my-live": "/live",
  "my-learning": "/learning",
  children: "/children",
  inbox: "/inbox",
  conversations: "/messages",
  tutor: "/tutor",
};

export function routeForLink(link: string | null | undefined): { route: string; tenantId: string | null } {
  if (!link) return { route: "/inbox", tenantId: null };
  const m = /^\/t\/([0-9a-f-]{36})(?:[/?][^#]*)?(?:#([a-z-]+))?$/i.exec(link);
  if (!m) return { route: "/inbox", tenantId: null };
  return { route: SECTIONS[m[2] ?? ""] ?? "/inbox", tenantId: m[1]!.toLowerCase() };
}
