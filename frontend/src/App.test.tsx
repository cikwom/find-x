import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import App from "./App";

describe("Find-X home", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/");
    sessionStorage.clear();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [], total: 0, limit: 20, offset: 0 }),
    }));
  });

  it("shows the two main lost-and-found journeys", () => {
    render(<App />);
    expect(screen.getByText(/Lost something\?/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /I lost something/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /I found something/i })).toBeInTheDocument();
  });
  it("offers password recovery from the sign-in dialog", () => {
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    fireEvent.click(screen.getByRole("button", { name: /forgot password/i }));
    expect(screen.getByRole("heading", { name: /reset your password/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send reset link/i })).toBeInTheDocument();
  });
  it("opens the finder claim review workspace for a signed-in member", async () => {
    sessionStorage.setItem("findx_token", "test-token");
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return { ok: true, json: async () => ({
          id: 7, email: "finder@example.com", display_name: "Finder",
          in_app_notifications_enabled: true, email_verified: true,
        }) };
      }
      if (url.includes("/items?")) {
        return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
      }
      return { ok: true, json: async () => [] };
    }));
    render(<App />);
    const space = await screen.findByLabelText("Your space");
    fireEvent.change(space, { target: { value: "review" } });
    expect(await screen.findByRole("heading", { name: "Claims to review" })).toBeInTheDocument();
    expect(screen.getByText(/When someone claims an item you reported found/i)).toBeInTheDocument();
  });

});
