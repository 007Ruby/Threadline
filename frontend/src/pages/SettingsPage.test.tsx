import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { PROJECT, renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { HOLD_TIMERS, hold } from "../test/hold";
import { SettingsPage } from "./SettingsPage";

const P = "/api/projects/p1";
const BASE = {
  [`GET ${P}/members/`]: [{ id: "m1", user_id: "u1", username: "ruby", display_name: "Ruby", email: "", role: "manager" }],
  [`GET ${P}/notes/`]: [{ id: "n1", note_type: "preference", text: "Be brief" }],
};

afterEach(() => vi.unstubAllGlobals());

test("a manager saves project details", async () => {
  const api = stubApi({ ...BASE, [`PATCH ${P}/`]: {} });
  renderInProject(<SettingsPage />);
  await userEvent.type(screen.getByLabelText("Employer"), "Marina Bay");
  await userEvent.click(screen.getByRole("button", { name: "Save details" }));
  expect(api.sent(`PATCH ${P}/`)[0]).toMatchObject({ employer_name: "Marina Bay" });
  expect(await screen.findByRole("status")).toHaveTextContent("Details saved.");
});

test("a member can't edit details or see member management", () => {
  stubApi(BASE);
  renderInProject(<SettingsPage />, "/", { ...PROJECT, my_role: "member", can_manage: false });
  expect(screen.getByLabelText("Project name")).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Save details" })).not.toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Project members" })).not.toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Delete project" })).not.toBeInTheDocument();
});

test("removing the last manager shows the server's message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "DELETE") return new Response(JSON.stringify({ detail: "A project needs at least one manager." }), { status: 400 });
      const data = (BASE as Record<string, unknown>)[`GET ${path}`];
      const found = data;
      return found === undefined ? new Response(null, { status: 404 }) : new Response(JSON.stringify(found));
    }),
  );
  renderInProject(<SettingsPage />);
  const remove = await screen.findByRole("button", { name: "Hold to remove ruby" });
  vi.useFakeTimers(HOLD_TIMERS);
  hold(remove);
  vi.useRealTimers();
  expect(await screen.findByText("A project needs at least one manager.")).toBeInTheDocument();
});

test("preferences and contract statements are saved separately", async () => {
  const api = stubApi({ ...BASE, [`POST ${P}/notes/`]: {} });
  renderInProject(<SettingsPage />);
  await userEvent.type(screen.getByLabelText(/Contract statements/), "Period is 14 days");
  await userEvent.click(screen.getByRole("button", { name: "Add to contract statements" }));
  expect(api.sent(`POST ${P}/notes/`)).toEqual([{ note_type: "contract_statement", text: "Period is 14 days" }]);
  expect(await screen.findByText("Be brief")).toBeInTheDocument();
});

test("a note can be deleted", async () => {
  const api = stubApi({ ...BASE, [`DELETE ${P}/notes/n1/`]: undefined });
  renderInProject(<SettingsPage />);
  const remove = await screen.findByRole("button", { name: "Hold to delete note: Be brief" });
  vi.useFakeTimers(HOLD_TIMERS);
  hold(remove);
  vi.useRealTimers();
  await vi.waitFor(() => expect(api.sent(`DELETE ${P}/notes/n1/`)).toHaveLength(1));
});
