import { request } from "@playwright/test";

/**
 * With SCHOOL_BILLING_MODE=saas the API gives a tenant without a subscription the default
 * plan (Free, with low limits). The other specs build tenants that need live classes, AI
 * and many members, so for this run the default is cleared: a tenant without a
 * subscription has no limits. billing.spec.ts subscribes its own tenant to its own plan.
 */
export default async function globalSetup() {
  if (process.env.E2E_BILLING !== "1") return;
  const api = process.env.E2E_API_URL ?? "http://localhost:8000";
  const ctx = await request.newContext({ baseURL: `${api}/api/v1/` });
  try {
    const login = await ctx.post("auth/login", { data: { email: process.env.E2E_ADMIN_EMAIL, password: process.env.E2E_ADMIN_PASSWORD } });
    if (!login.ok()) throw new Error(`admin sign-in failed: ${login.status()}`);
    const { access_token } = (await login.json()) as { access_token: string };
    const put = await ctx.put("platform/billing/settings", {
      headers: { Authorization: `Bearer ${access_token}` },
      data: { values: { default_plan_code: null } },
    });
    if (!put.ok()) throw new Error(`clearing the default plan failed: ${put.status()} ${await put.text()}`);
  } finally {
    await ctx.dispose();
  }
}
