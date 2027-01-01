import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { HOLD_TIMERS, hold } from "../test/hold";
import { PROJECT, renderInProject } from "../test/project";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { DeletedProjects, DeleteProject } from "./DeleteProject";

const USER = { id: "1", email: "a@b.test", display_name: "A", role: "admin", company_name: "Co" };
const GONE = { id: "p1", name: "Marina", deleted_at: "2027-01-01T09:00:00Z", deleted_by: "Ruby" };

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("deleting needs a two second hold, and says it closes for everyone", async () => {
  const api = stubApi({ "DELETE /api/projects/p1/": undefined });
  renderInProject(<DeleteProject project={PROJECT} />);
  expect(screen.getByText(/closes for everyone on it/)).toBeInTheDocument();
  const button = screen.getByRole("button", { name: "Hold to delete Marina" });
  vi.useFakeTimers(HOLD_TIMERS);
  hold(button, 500);
  expect(api.sent("DELETE /api/projects/p1/")).toHaveLength(0);
  hold(button);
  vi.useRealTimers();
  await waitFor(() => expect(api.sent("DELETE /api/projects/p1/")).toHaveLength(1));
  expect(await screen.findByText(/Deleted “Marina”. You can restore it from Settings/)).toBeInTheDocument();
});

test("someone whose only project was deleted can restore it or start another", async () => {
  let deleted = true;
  const api = stubApi({
    "GET /api/auth/me/": USER,
    "GET /api/projects/": () => (deleted ? [] : [PROJECT]),
    "GET /api/projects/deleted/": () => (deleted ? [GONE] : []),
    "POST /api/projects/p1/restore/": () => {
      deleted = false;
      return PROJECT;
    },
  });
  renderApp(<App />);
  expect(await screen.findByRole("button", { name: "Create project" })).toBeInTheDocument();
  expect(await screen.findByText("Deleted 01 Jan 2027 by Ruby")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Restore Marina" }));
  expect(await screen.findByLabelText("Project")).toHaveValue("p1");
  expect(api.sent("POST /api/projects/p1/restore/")).toHaveLength(1);
});

test("nothing shows when no project was deleted", async () => {
  const api = stubApi({ "GET /api/projects/deleted/": [] });
  renderApp(<DeletedProjects />);
  await waitFor(() => expect(api.sent("GET /api/projects/deleted/")).toHaveLength(1));
  expect(screen.queryByRole("region", { name: "Deleted projects" })).not.toBeInTheDocument();
});
