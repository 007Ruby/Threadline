import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { renderApp } from "../test/render";
import { stubApi } from "../test/stubApi";

const USER = { id: "1", email: "a@b.test", display_name: "A", role: "admin", company_name: "Co" };
const project = (id: string, my_role: string | null) => ({
  id, name: `Project ${id}`, employer_name: "", contractor_name: "", engineer_name: "", my_role, can_manage: true,
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("a new user can create their first project", async () => {
  const projects: unknown[] = [];
  const api = stubApi({
    "GET /api/auth/me/": USER,
    "GET /api/projects/": () => projects,
    "POST /api/projects/": () => {
      projects.push(project("p1", "manager"));
      return projects[0];
    },
  });
  renderApp(<App />);
  await userEvent.type(await screen.findByLabelText("Project name"), "Marina");
  await userEvent.click(screen.getByRole("button", { name: "Create project" }));
  expect(api.sent("POST /api/projects/")).toEqual([{ name: "Marina" }]);
  expect(await screen.findByRole("navigation", { name: "Main" })).toBeInTheDocument();
  expect(screen.queryByText("Create your first project")).not.toBeInTheDocument();
});

test("the selector only offers projects the user belongs to", async () => {
  stubApi({
    "GET /api/auth/me/": USER,
    "GET /api/projects/": [project("a", "manager"), project("b", "member"), project("c", null)],
  });
  renderApp(<App />);
  const select = await screen.findByLabelText("Project");
  expect([...select.querySelectorAll("option")].map((option) => option.textContent)).toEqual(["Project a", "Project b", "New project…"]);
});

test("the selected project is remembered", async () => {
  stubApi({ "GET /api/auth/me/": USER, "GET /api/projects/": [project("a", "manager"), project("b", "member")] });
  renderApp(<App />);
  await userEvent.selectOptions(await screen.findByLabelText("Project"), "Project b");
  expect(localStorage.getItem("selected-project")).toBe("b");
});

test("a failed project list shows an error", async () => {
  stubApi({ "GET /api/auth/me/": USER });
  renderApp(<App />);
  expect(await screen.findByRole("alert")).toBeInTheDocument();
});

test("someone with one project can start another, and lands on its contract", async () => {
  const projects = [project("a", "manager")];
  const api = stubApi({
    "GET /api/auth/me/": USER,
    "GET /api/projects/": () => projects,
    "POST /api/projects/": () => {
      projects.push(project("b", "manager"));
      return projects[1];
    },
    "GET /api/projects/b/contract/text/": { parts: [] },
    "GET /api/projects/b/contract/": { parts: [], documents: [], can_manage: true },
  });
  renderApp(<App />);
  await userEvent.selectOptions(await screen.findByLabelText("Project"), "New project…");
  expect(await screen.findByRole("heading", { name: "New project" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Project name"), " Project b ");
  await userEvent.click(screen.getByRole("button", { name: "Create project" }));
  expect(await screen.findByRole("button", { name: "Upload the contract" })).toBeInTheDocument();
  expect(api.sent("POST /api/projects/")).toEqual([{ name: "Project b" }]);
  expect(screen.getByLabelText("Project")).toHaveValue("b");
  expect(localStorage.getItem("selected-project")).toBe("b");
});

test("cancelling a new project goes back to where you were", async () => {
  stubApi({ "GET /api/auth/me/": USER, "GET /api/projects/": [project("a", "manager")] });
  renderApp(<App />, "/calendar");
  await userEvent.selectOptions(await screen.findByLabelText("Project"), "New project…");
  await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("link", { name: "Calendar" })).toHaveClass("active");
  expect(screen.getByLabelText("Project")).toHaveValue("a");
});

test("switching project from one event goes to Today, as the event isn't in the other project", async () => {
  stubApi({ "GET /api/auth/me/": USER, "GET /api/projects/": [project("a", "manager"), project("b", "member")] });
  renderApp(<App />, "/events/e1");
  await userEvent.selectOptions(await screen.findByLabelText("Project"), "Project b");
  expect(screen.getByRole("link", { name: "Today" })).toHaveClass("active");
});
