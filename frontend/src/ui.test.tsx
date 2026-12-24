import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Pagination, Result } from "./components";
import { AuthPage } from "./layout";
import { LogSearch } from "./logs";
import { IncidentPage } from "./incidents";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("LogLens interfaces", () => {
  it("sends registration fields and navigates to projects", async () => {
    const fetcher = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        id: "a",
        name: "Alex",
        email: "alex@example.test",
      }),
    });
    vi.stubGlobal("fetch", fetcher);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/register"]}>
          <Routes>
            <Route path="/register" element={<AuthPage register />} />
            <Route path="/projects" element={<h1>Projects</h1>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Name"), "Alex");
    await user.type(screen.getByLabelText("Email"), "alex@example.test");
    await user.type(screen.getByLabelText("Password"), "a long passphrase");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(
      await screen.findByRole("heading", { name: "Projects" }),
    ).toBeVisible();
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({
      name: "Alex",
      email: "alex@example.test",
      password: "a long passphrase",
    });
  });

  it("debounces log search", async () => {
    const handler = vi.fn();
    render(<LogSearch value="" onSearch={handler} />);
    await userEvent.type(
      screen.getByRole("textbox", { name: "Search logs" }),
      "timeout",
    );
    expect(handler).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(handler).toHaveBeenCalledExactlyOnceWith("timeout"),
    );
  });

  it("paginates forward and disables the unavailable direction", async () => {
    const handler = vi.fn();
    render(<Pagination page={1} next change={handler} />);
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(handler).toHaveBeenCalledWith(2);
  });

  it("presents loading and recovery states", async () => {
    const retry = vi.fn();
    const { rerender } = render(<Result pending>Content</Result>);
    expect(screen.getByRole("status", { name: "Loading" })).toBeVisible();
    rerender(
      <Result error={new Error("Unavailable")} retry={retry}>
        Content
      </Result>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Unavailable");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("records resolution notes, refreshes the incident and presents the new status", async () => {
    const row = {
      title: "Gateway incident",
      severity: "ERROR",
      status: "Open",
      description: "Elevated timeouts",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:01:00Z",
      logs: [],
      activity: [],
      resolution_notes: null as string | null,
    };
    const fetcher = vi.fn(async (_path: string, options: RequestInit) => {
      if (options.method === "PATCH") {
        const update = JSON.parse(String(options.body));
        row.status = update.status;
        row.resolution_notes = update.resolution;
      }
      return { ok: true, json: async () => ({ ...row }) };
    });
    vi.stubGlobal("fetch", fetcher);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/p/1/incidents/2"]}>
          <Routes>
            <Route
              path="/p/:projectId/incidents/:incidentId"
              element={<IncidentPage />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.type(
      await screen.findByLabelText("Resolution notes"),
      "Restored the gateway",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Resolve incident" }),
    );
    expect(
      await screen.findByRole("button", { name: "Reopen incident" }),
    ).toBeVisible();
    expect(screen.getByText("Resolution · Restored the gateway")).toBeVisible();
  });
});
