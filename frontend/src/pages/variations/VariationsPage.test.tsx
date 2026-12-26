import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../../App";
import { renderInProject } from "../../test/project";
import { renderApp } from "../../test/render";
import { stubApi } from "../../test/stubApi";
import { VARIATION, variationStep } from "../../test/variations";
import { VariationsPage } from "./VariationsPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

test("each one shows where it's at, with its claim and its statement linked", async () => {
  const claimed = { ...VARIATION, status: "Not agreed, claimed in an event", event: { id: "e9", title: "Plant move: claim" }, payment: { id: "o1", month: "October 2026" } };
  stubApi({ [`GET ${P}/variations/`]: { variations: [claimed, { ...VARIATION, id: "v2", title: "Door hardware", reference: "", instructed_on: null }], next: [] } });
  renderInProject(<VariationsPage />);
  const [, first, second] = await screen.findAllByRole("row");
  expect(within(first!).getByRole("link", { name: "Rooftop plant move" })).toHaveAttribute("href", "/variations/v1");
  expect(within(first!).getByRole("link", { name: "Plant move: claim" })).toHaveAttribute("href", "/events/e9");
  expect(within(first!).getByRole("link", { name: "October 2026's statement" })).toHaveAttribute("href", "/payments?payment=o1");
  expect(within(second!).getByText("No date recorded")).toBeInTheDocument();
});

test("the most urgent ones come first, each with a way to open it", async () => {
  stubApi({ [`GET ${P}/variations/`]: { variations: [VARIATION], next: [{ ...variationStep("difference", { short: "Rooftop plant move: not agreed" }), more: 0 }] } });
  renderInProject(<VariationsPage />);
  const step = await screen.findByRole("article", { name: "Rooftop plant move: not agreed" });
  expect(within(step).getByRole("link", { name: "Open Rooftop plant move" })).toHaveAttribute("href", "/variations/v1");
});

test("one can be added by hand", async () => {
  const api = stubApi({ [`GET ${P}/variations/`]: { variations: [], next: [] }, [`POST ${P}/variations/`]: VARIATION });
  renderInProject(<VariationsPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Add" }));
  await userEvent.type(screen.getByLabelText("What's changing"), "Fire doors");
  await userEvent.type(screen.getByLabelText("Its number (optional)"), "EI-035");
  await userEvent.click(screen.getByRole("button", { name: "Add this variation" }));
  expect(api.sent(`POST ${P}/variations/`)).toEqual([{ title: "Fire doors", reference: "EI-035", description: "", instructed_on: null, in_writing: true }]);
});

test("Variations sits after Payments in the menu", async () => {
  stubApi({ "GET /api/auth/me/": { username: "ruby" }, "GET /api/projects/": [{ id: "p1", name: "Marina", my_role: "manager", can_manage: true }], [`GET ${P}/variations/`]: { variations: [], next: [] } });
  renderApp(<App />, "/variations");
  expect(await screen.findByRole("heading", { name: "Variations" })).toBeInTheDocument();
  const links = within(screen.getByRole("navigation", { name: "Main" })).getAllByRole("link").map((link) => link.textContent);
  expect(links.indexOf("Variations")).toBe(links.indexOf("Payments") + 1);
});
