import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { Breadcrumbs } from "./Breadcrumbs";
import { TOAST_MS, ToastProvider, useToast } from "./Toast";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function Trigger({ onUndo }: { onUndo?: () => void }) {
  const toast = useToast();
  return <button type="button" onClick={() => toast({ message: "Filed under Groundwater", onAction: onUndo })}>File</button>;
}

test("a toast confirms an action and offers undo", async () => {
  const undo = vi.fn();
  render(<ToastProvider><Trigger onUndo={undo} /></ToastProvider>);
  await userEvent.click(screen.getByRole("button", { name: "File" }));
  const toast = screen.getByRole("status");
  expect(toast).toHaveTextContent("Filed under Groundwater");
  await userEvent.click(within(toast).getByRole("button", { name: "Undo" }));
  expect(undo).toHaveBeenCalledOnce();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

test("a toast closes by itself, or when dismissed", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  render(<ToastProvider><Trigger /></ToastProvider>);
  await userEvent.click(screen.getByRole("button", { name: "File" }));
  expect(within(screen.getByRole("status")).queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  act(() => vi.advanceTimersByTime(TOAST_MS));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "File" }));
  await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

test("breadcrumbs link back up and mark the current page", () => {
  render(<MemoryRouter><Breadcrumbs trail={[{ label: "Events", to: "/events" }, { label: "Groundwater" }]} /></MemoryRouter>);
  const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
  expect(within(crumbs).getByRole("link", { name: "Events" })).toHaveAttribute("href", "/events");
  expect(within(crumbs).getByText("Groundwater")).toHaveAttribute("aria-current", "page");
});

test("the menu shows what's waiting behind Inbox and Events", async () => {
  stubApi({
    "GET /api/auth/me/": { id: "1", display_name: "Ruby", role: "admin", company_name: "Gulf" },
    "GET /api/projects/": [{ id: "p1", name: "Marina", my_role: "manager", can_manage: true }],
    "GET /api/projects/p1/brief/": { new_today: 1, decisions_needed: 4, due_soon: 0 },
    "GET /api/projects/p1/events/": [{ id: "e1", title: "A", suggestion_count: 2 }, { id: "e2", title: "B", suggestion_count: 1 }],
  });
  renderApp(<App />);
  const nav = await screen.findByRole("navigation", { name: "Main" });
  expect(await within(nav).findByTitle("emails to sort")).toHaveTextContent("4");
  expect(within(nav).getByTitle("suggestions to review")).toHaveTextContent("3");
});

test("nothing waiting shows no counts", async () => {
  stubApi({
    "GET /api/auth/me/": { id: "1", display_name: "Ruby", role: "admin", company_name: "Gulf" },
    "GET /api/projects/": [{ id: "p1", name: "Marina", my_role: "manager", can_manage: true }],
    "GET /api/projects/p1/brief/": { new_today: 0, decisions_needed: 0, due_soon: 0 },
    "GET /api/projects/p1/events/": [],
  });
  renderApp(<App />);
  const nav = await screen.findByRole("navigation", { name: "Main" });
  expect(within(nav).getByRole("link", { name: "Inbox" })).toBeInTheDocument();
  expect(within(nav).queryByTitle("emails to sort")).not.toBeInTheDocument();
});
