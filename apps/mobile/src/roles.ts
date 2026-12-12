/** Which screens a membership role sees. The server still checks every request. */
export type Audience = "student" | "teacher" | "guardian" | "staff";

const STAFF = new Set(["organization_owner", "organization_admin", "school_admin", "academic_deputy", "counselor", "content_manager"]);

export function audienceOf(role: string | null): Audience {
  if (role === "student") return "student";
  if (role === "teacher") return "teacher";
  if (role === "parent_guardian") return "guardian";
  if (role && STAFF.has(role)) return "staff";
  return "student";
}

export const teaches = (a: Audience) => a === "teacher" || a === "staff";
