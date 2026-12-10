import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider, useAuth } from "@/components/AuthProvider";
import { setAccessToken } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const tokenBody = {
  access_token: "t",
  token_type: "bearer",
  expires_in: 600,
  user: { id: "u", email: "a@b.example.com", display_name: "A", platform_role: null, permissions: [], memberships: [] },
};

function Probe() {
  const { status, retry } = useAuth();
  return (
    <div>
      <p>{status}</p>
      <button onClick={retry}>retry</button>
    </div>
  );
}

describe("AuthProvider session restore", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("does not sign the user out when the refresh endpoint is temporarily down", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(503, { error: { code: "service_unavailable" } }))
      .mockResolvedValueOnce(json(200, tokenBody));
    vi.stubGlobal("fetch", fetchMock);
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );
    expect(await screen.findByText("unavailable")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "retry" }));
    expect(await screen.findByText("authenticated")).toBeTruthy();
  });

  it("is anonymous when the refresh cookie is refused", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, { error: { code: "unauthorized" } })));
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    );
    expect(await screen.findByText("anonymous")).toBeTruthy();
  });
});
