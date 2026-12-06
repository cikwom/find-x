import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "./App";

describe("Find-X home", () => {
  beforeEach(() => {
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
});
