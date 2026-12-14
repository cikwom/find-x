import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import App from "./App";

describe("Find-X home", () => {
  beforeEach(() => {
    cleanup();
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
  it("opens a dedicated sign-in page with password recovery", () => {
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    fireEvent.click(screen.getByRole("button", { name: /forgot password/i }));
    expect(screen.getByRole("heading", { name: /reset your password/i })).toBeInTheDocument();
    expect(screen.getByRole("main").querySelector(".auth-card")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send reset link/i })).toBeInTheDocument();
  });
  it("does not impose the registration password length on existing accounts", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/login")) {
        expect(new URLSearchParams(String(init?.body)).get("password")).toBe("short123");
        return { ok: true, json: async () => ({ access_token: "signed-in-token" }) };
      }
      if (url.endsWith("/auth/me")) return { ok: true, json: async () => ({
        id: 5, email: "member@example.test", display_name: "Member",
        in_app_notifications_enabled: true, email_verified: true,
      }) };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    fireEvent.change(screen.getByLabelText(/email address/i), { target: { value: "member@example.test" } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: "short123" } });
    expect(screen.getByRole("button", { name: /^sign in$/i })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByText(/you're signed in/i)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/login", expect.objectContaining({ method: "POST" }));
  });

  it("lets visitors show and hide their password on the sign-in page", () => {
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    const password = screen.getByLabelText(/^password/i) as HTMLInputElement;
    expect(password.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: /show password/i }));
    expect(password.type).toBe("text");
    fireEvent.click(screen.getByRole("button", { name: /hide password/i }));
    expect(password.type).toBe("password");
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

  it("lets visitors open public listing details without signing in", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        items: [{
          id: 12, name: "Black backpack", description: "Found near the bus stop beside the market.",
          category: "Bags", location: "Wuse 2, Abuja", date_reported: "2026-12-08",
          item_type: "found", status: "active",
        }],
        total: 1, limit: 50, offset: 0,
      }),
    }));
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /view details/i }));
    expect(screen.getByRole("dialog", { name: /black backpack/i })).toBeInTheDocument();
    expect(screen.getByText("Wuse 2, Abuja")).toBeInTheDocument();
    expect(within(screen.getByRole("dialog", { name: /black backpack/i })).getByRole("button", { name: /this might be mine/i })).toBeInTheDocument();
  });

  it("explains that browsing is public and offers a simple account path for reporting", () => {
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /report an item/i }));
    expect(screen.getByText(/browse and search Find-X without registering/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /create free account/i }));
    expect(screen.getByRole("heading", { name: /create your account/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/your name/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^password/i)).toBeInTheDocument();
  });


  it("shows approved success stories to visitors without an account", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/success-stories")) return { ok: true, json: async () => [{
        id: 3, title: "A backpack finds its way home",
        summary: "Two community members completed a safe return through Find-X.",
        completed_at: "2026-12-10T10:00:00Z",
      }] };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 20, offset: 0 }) };
    }));
    render(<App />);
    expect(await screen.findByRole("heading", { name: "A backpack finds its way home" })).toBeInTheDocument();
    expect(screen.getByText(/Shared with mutual consent/i)).toBeInTheDocument();
  });

  it("lets a reunion participant independently opt in and withdraw consent", async () => {
    sessionStorage.setItem("findx_token", "participant-token");
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return { ok: true, json: async () => ({
        id: 12, email: "participant@example.test", display_name: "Participant",
        in_app_notifications_enabled: true, email_verified: true,
      }) };
      if (url.includes("/reunions/me")) return { ok: true, json: async () => [{
        id: 41, item_name: "Umbrella", finder_id: 12, claimant_id: 15, completed_at: "2026-12-10T10:00:00Z",
      }] };
      if (url.includes("/story-consent") && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        return { ok: true, json: async () => ({
          reunion_id: 41, finder_consented: body.consent, claimant_consented: false,
          status: body.consent ? "pending" : "withdrawn",
        }) };
      }
      if (url.includes("/story-consent")) return { ok: true, json: async () => ({
        reunion_id: 41, finder_consented: false, claimant_consented: false, status: "pending",
      }) };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      if (url.includes("/items?")) return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
      return { ok: true, json: async () => [] };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Your space"), { target: { value: "reunions" } });
    expect(await screen.findByRole("heading", { name: "Reunions & stories" })).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: /I agree to share anonymously/i }));
    expect(await screen.findByRole("button", { name: /Withdraw my consent/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Withdraw my consent/i }));
    expect(await screen.findByText(/Your consent has been withdrawn/i)).toBeInTheDocument();
  });

  it("requires an explicit privacy attestation before an admin can publish a story", async () => {
    sessionStorage.setItem("findx_token", "admin-token");
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) return { ok: true, json: async () => ({
        id: 99, email: "moderator@example.test", display_name: "Moderator",
        in_app_notifications_enabled: true, email_verified: true,
      }) };
      if (url.includes("/admin/overview")) return { ok: true, json: async () => ({
        active_items: 0, hidden_items: 0, resolved_items: 0, pending_claims: 0,
        pending_reports: 0, active_users: 2, suspended_users: 0,
      }) };
      if (url.includes("/admin/success-stories")) return { ok: true, json: async () => [{
        id: 6, reunion_id: 41, finder_consented: true, claimant_consented: true,
        status: "pending", item_name_for_moderation: "Umbrella", created_at: "2026-12-10T10:00:00Z",
      }] };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      if (url.includes("/items?")) return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
      return { ok: true, json: async () => [] };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Your space"), { target: { value: "admin" } });
    expect(await screen.findByRole("heading", { name: "Success stories awaiting review" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Public title"), { target: { value: "A lost umbrella finds its way home" } });
    fireEvent.change(screen.getByLabelText("Public summary"), { target: { value: "Two community members completed a safe return through Find-X. Both chose to share this anonymous story." } });
    const publish = screen.getByRole("button", { name: /Approve & publish/i });
    expect(publish).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/I have checked this story/i));
    expect(publish).toBeEnabled();
  });


  it("shows real public activity totals and refreshes the account welcome panel", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/items/facets")) return { ok: true, json: async () => ({
        total_active: 24, lost_count: 9, found_count: 15, categories: [], locations: [],
      }) };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
    }));
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText("24")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText(/Updated every minute/i)).toBeInTheDocument();
  });

  it("provides accessible controls to move between approved anonymous stories", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/success-stories")) return { ok: true, json: async () => [
        { id: 1, title: "A bag makes its way home", summary: "Two people agreed to share this anonymous reunion with the community.", completed_at: "2026-12-10T10:00:00Z" },
        { id: 2, title: "A phone is safely returned", summary: "A community member helped return a phone after both people consented.", completed_at: "2026-12-11T10:00:00Z" },
      ] };
      if (url.includes("/items/facets")) return { ok: true, json: async () => ({ total_active: 0, lost_count: 0, found_count: 0, categories: [], locations: [] }) };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
    }));
    render(<App />);
    fireEvent.click(within(screen.getAllByRole("banner")[0]).getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText("A bag makes its way home")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /next success story/i }));
    expect(await screen.findByText("A phone is safely returned")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /previous success story/i }));
    expect(await screen.findByText("A bag makes its way home")).toBeInTheDocument();
  });


  it("shows live community activity on the public landing page without signing in", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/items/facets")) return { ok: true, json: async () => ({ total_active: 31, lost_count: 12, found_count: 19, categories: [], locations: [] }) };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
    }));
    render(<App />);
    expect(await screen.findByText("31")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("19")).toBeInTheDocument();
    expect(screen.getByText(/Real activity from public Find-X listings/i)).toBeInTheDocument();
  });


  it("filters public listings by category, location and date without signing in", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/items/facets")) return { ok: true, json: async () => ({
        total_active: 2, lost_count: 0, found_count: 2,
        categories: [{ value: "Documents", count: 2 }],
        locations: [{ value: "Wuse 2, Abuja", count: 2 }],
      }) };
      if (url.includes("/items?") && url.includes("category=Documents")) return { ok: true, json: async () => ({
        items: [{ id: 27, name: "Blue document folder", description: "Found near a public library.", category: "Documents", location: "Wuse 2, Abuja", date_reported: "2026-12-04", item_type: "found", status: "active" }],
        total: 1, limit: 50, offset: 0,
      }) };
      if (url.includes("/success-stories")) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Filter by category"), { target: { value: "Documents" } });
    fireEvent.change(screen.getByLabelText("Filter by location"), { target: { value: "Wuse 2, Abuja" } });
    fireEvent.change(screen.getByLabelText("Date from"), { target: { value: "2026-12-01" } });
    fireEvent.change(screen.getByLabelText("Date to"), { target: { value: "2026-12-10" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByRole("heading", { name: "Blue document folder" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([input]) => {
      const url = String(input);
      return url.includes("category=Documents") && url.includes("location=") && url.includes("date_from=2026-12-01") && url.includes("date_to=2026-12-10");
    })).toBe(true);
  });

});
