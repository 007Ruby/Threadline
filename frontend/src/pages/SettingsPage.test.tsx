import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { HOLD_TIMERS, hold } from "../test/hold";
import { renderInProject } from "../test/project";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";
import { SettingsPage } from "./SettingsPage";

const P = "/api/projects/p1";
const USER = { id: "1", email: "a@b.test", display_name: "A", role: "admin", company_name: "Co" };
const BASE = {
  [`GET ${P}/notes/`]: [{ id: "n1", note_type: "preference", text: "Be brief" }, { id: "n2", note_type: "contract_statement", text: "The site opens at 7" }],
  [`GET ${P}/forwarding/`]: { active: false, address: "" },
  "GET /api/auth/company/domains/": { domains: [], suggested: [], can_edit: true },
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("Settings holds only what's the same in every project", async () => {
  stubApi(BASE);
  renderInProject(<SettingsPage />);
  expect(await screen.findByText("Be brief")).toBeInTheDocument();
  for (const name of ["Email forwarding", "Chatbot preferences", "Company email domains"]) {
    expect(screen.getByRole("region", { name })).toBeInTheDocument();
  }
  for (const name of ["Project details", "Project members", "Contract dates", "Delete project"]) {
    expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
  }
  expect(screen.queryByText("The site opens at 7")).not.toBeInTheDocument();
});

test("a preference can be added and deleted", async () => {
  const api = stubApi({ ...BASE, [`POST ${P}/notes/`]: {}, [`DELETE ${P}/notes/n1/`]: undefined });
  renderInProject(<SettingsPage />);
  await userEvent.type(screen.getByLabelText(/Preferences/), "Use tables");
  await userEvent.click(screen.getByRole("button", { name: "Add to preferences" }));
  expect(api.sent(`POST ${P}/notes/`)).toEqual([{ note_type: "preference", text: "Use tables" }]);
  const remove = await screen.findByRole("button", { name: "Hold to delete note: Be brief" });
  vi.useFakeTimers(HOLD_TIMERS);
  hold(remove);
  vi.useRealTimers();
  await vi.waitFor(() => expect(api.sent(`DELETE ${P}/notes/n1/`)).toHaveLength(1));
});

test("Settings sits with the account, apart from the project's pages, and opens with no project", async () => {
  stubApi({ ...BASE, "GET /api/auth/me/": USER, "GET /api/projects/": [], "GET /api/projects/deleted/": [] });
  renderApp(<App />);
  const account = await screen.findByRole("navigation", { name: "Account" });
  expect(within(screen.getByRole("navigation", { name: "Main" })).queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  await screen.findByRole("button", { name: "Create project" });
  await userEvent.click(within(account).getByRole("link", { name: "Settings" }));
  expect(await screen.findByRole("region", { name: "Company email domains" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Email forwarding" })).not.toBeInTheDocument();
});
