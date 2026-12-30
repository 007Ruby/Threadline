import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { toIso } from "../data/dates";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { NewEventPage } from "./NewEventPage";

const P = "/api/projects/p1";
const EMAIL: Item = {
  id: "a", type: "email", title: "Groundwater in Building D excavation", body: "", occurred_on: "2026-11-27", added_at: "",
  event_id: null, event_title: null, tab: "action", email: null, suggestion: null,
};
const SUGGESTED: Item = {
  ...EMAIL,
  suggestion: {
    id: "s1", type: "new_event", reason: "Nothing fits.", event_id: null, event_title: null,
    title: "Unforeseen groundwater at Building D", description: "Water at -4.2 m.", occurred_on: "2026-11-27",
    cause: "site_conditions", cause_label: "Site conditions", cause_name: "", cause_quote: "water standing at -4.2 m", in_writing: true,
  },
};

function Where() {
  const location = useLocation();
  return <p>At {location.pathname + location.search}</p>;
}

function renderAt(route: string) {
  renderInProject(
    <Routes>
      <Route path="/events/new" element={<NewEventPage />} />
      <Route path="*" element={<Where />} />
    </Routes>,
    route,
  );
}

afterEach(() => vi.unstubAllGlobals());

test("a suggested event is filled in, editable, and returns to the inbox ready to save", async () => {
  const api = stubApi({ [`GET ${P}/items/a/`]: SUGGESTED, [`POST ${P}/events/`]: { id: "e9" } });
  renderAt("/events/new?item=a");
  expect(await screen.findByLabelText("Title")).toHaveValue("Unforeseen groundwater at Building D");
  expect(screen.getByLabelText("Description")).toHaveValue("Water at -4.2 m.");
  expect(screen.getByText(/The AI filled this in/)).toBeInTheDocument();
  expect(screen.getByRole("radio", { name: /^Site conditions/ })).toBeChecked();
  expect(screen.getByText("water standing at -4.2 m")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("First step: tell the Engineer what you found");
  await userEvent.clear(screen.getByLabelText("Title"));
  await userEvent.type(screen.getByLabelText("Title"), "Groundwater, Building D");
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([
    { title: "Groundwater, Building D", description: "Water at -4.2 m.", type: "site_conditions", occurred_on: "2026-11-27", aware_on: "2026-11-27", suggestion_id: "s1" },
  ]);
  expect(await screen.findByText("At /?item=a&event=e9")).toBeInTheDocument();
});

test("without a suggestion, the email's subject is the starting title", async () => {
  const api = stubApi({ [`GET ${P}/items/a/`]: EMAIL, [`POST ${P}/events/`]: { id: "e9" } });
  renderAt("/events/new?item=a");
  expect(await screen.findByLabelText("Title")).toHaveValue("Groundwater in Building D excavation");
  await userEvent.click(screen.getByRole("radio", { name: /^Site conditions/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)[0]).not.toHaveProperty("suggestion_id");
});

test("cancel goes back to the item", async () => {
  stubApi({ [`GET ${P}/items/a/`]: EMAIL });
  renderAt("/events/new?item=a");
  expect(await screen.findByRole("link", { name: "Cancel" })).toHaveAttribute("href", "/?item=a");
});

test("a blank new event opens its own page after saving", async () => {
  const api = stubApi({ [`POST ${P}/events/`]: { id: "e9" } });
  renderAt("/events/new");
  await userEvent.type(screen.getByLabelText("Title"), "Crane");
  expect(screen.getByRole("button", { name: "Save event" })).toBeDisabled();
  await userEvent.click(screen.getByRole("radio", { name: /^Other/ }));
  expect(screen.getByRole("button", { name: "Save event" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("What would you call it?"), "Plant breakdown");
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(await screen.findByText("At /events/e9")).toBeInTheDocument();
  expect(api.sent(`POST ${P}/events/`)[0]).toMatchObject({ aware_on: toIso(new Date()), type: "other", type_name: "Plant breakdown" });
});

test("when the email doesn't show the cause, nothing is chosen for you", async () => {
  stubApi({ [`GET ${P}/items/a/`]: { ...SUGGESTED, suggestion: { ...SUGGESTED.suggestion, cause: null, cause_label: "", cause_quote: "" } } });
  renderAt("/events/new?item=a");
  expect(await screen.findByText("The email doesn't make this clear, so pick one.")).toBeInTheDocument();
  for (const choice of screen.getAllByRole("radio")) expect(choice).not.toBeChecked();
  expect(screen.getByRole("button", { name: "Save event" })).toBeDisabled();
});

test("the day you became aware starts from the earlier of the two dates, and can be changed", async () => {
  const api = stubApi({ [`GET ${P}/items/a/`]: { ...SUGGESTED, suggestion: { ...SUGGESTED.suggestion, occurred_on: "2026-11-24" } }, [`POST ${P}/events/`]: { id: "e9" } });
  renderAt("/events/new?item=a");
  const aware = await screen.findByLabelText(/When did you become aware of it\?/);
  expect(aware).toHaveValue("2026-11-24");
  await userEvent.clear(aware);
  await userEvent.type(aware, "2026-11-25");
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)[0]).toMatchObject({ aware_on: "2026-11-25", occurred_on: "2026-11-24" });
});

test("a variation says how it began, and one you noticed isn't asked how you were told", async () => {
  const api = stubApi({ [`POST ${P}/events/`]: { id: "e9" } });
  renderAt("/events/new");
  await userEvent.type(screen.getByLabelText("Title"), "Lobby stone");
  await userEvent.click(screen.getByRole("radio", { name: /^Variation/ }));
  expect(screen.getByRole("radio", { name: "Verbally" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("radio", { name: "You think it's a change, and nobody has said so" }));
  expect(screen.queryByRole("radio", { name: "Verbally" })).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("tell the Engineer you think it's a change, with a notice.");
  await userEvent.click(screen.getByRole("radio", { name: "They asked you for a proposal" }));
  expect(screen.getByRole("status")).toHaveTextContent("Starting before a variation order arrives may risk time or money.");
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)[0]).toMatchObject({ began: "requested", in_writing: true });
});
