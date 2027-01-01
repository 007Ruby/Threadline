import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ProjectDetails } from "./contract/ProjectDetails";

const P = "/api/projects/p1";
const BASE = {
  [`GET ${P}/members/`]: [{ id: "m1", user_id: "u1", username: "ruby", display_name: "", email: "", role: "manager" }],
  [`GET ${P}/notes/`]: [],
};

afterEach(() => vi.unstubAllGlobals());

test("a manager adds a member by username and role", async () => {
  const api = stubApi({ ...BASE, [`POST ${P}/members/`]: {} });
  renderInProject(<ProjectDetails />);
  await userEvent.type(screen.getByLabelText("Username to add"), " sam.k ");
  await userEvent.selectOptions(screen.getByLabelText("Role"), "Manager");
  await userEvent.click(screen.getByRole("button", { name: "Add member" }));
  expect(api.sent(`POST ${P}/members/`)).toEqual([{ username: "sam.k", role: "manager" }]);
});

test("an unknown username shows the server's message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(JSON.stringify({ username: ["No account with this username can be added."] }), { status: 400 });
      }
      const found = (BASE as Record<string, unknown>)[`GET ${path}`];
      return found === undefined ? new Response(null, { status: 404 }) : new Response(JSON.stringify(found));
    }),
  );
  renderInProject(<ProjectDetails />);
  await userEvent.type(screen.getByLabelText("Username to add"), "nobody");
  await userEvent.click(screen.getByRole("button", { name: "Add member" }));
  expect(await screen.findByText("No account with this username can be added.")).toBeInTheDocument();
});

test("members are listed by username", async () => {
  stubApi(BASE);
  renderInProject(<ProjectDetails />);
  expect(await screen.findByText("ruby (manager)")).toBeInTheDocument();
});
