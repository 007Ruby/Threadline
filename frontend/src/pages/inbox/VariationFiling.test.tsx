import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { NewEventPage } from "../NewEventPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());
const EMAIL: Item = {
  id: "i1", type: "email", title: "Engineer's Instruction EI-044: podium waterproofing", body: "", occurred_on: "2026-12-14", added_at: "", event_id: null, event_title: null, tab: "action", email: null,
  suggestion: { id: "s1", type: "new_event", is_variation: true, reason: "It tells you to change the membrane.", event_id: null, event_title: null, title: "Podium waterproofing", description: "", occurred_on: "2026-12-14" },
};
const Where = () => <p>At {useLocation().pathname}{useLocation().search}</p>;
const openForm = async () => {
  const api = stubApi({ [`GET ${P}/items/i1/`]: EMAIL, [`POST ${P}/events/`]: { id: "e9" } });
  renderInProject(<Routes><Route path="/events/new" element={<NewEventPage />} /><Route path="*" element={<Where />} /></Routes>, "/events/new?item=i1");
  await screen.findByLabelText("Title");
  return api;
};

test("a suggested variation is made with its number, then ticked for the email", async () => {
  const api = await openForm();
  expect(screen.getByRole("radio", { name: /^A variation/ })).toBeChecked();
  expect(screen.getByLabelText("Its number (optional)")).toHaveValue("EI-044");
  await userEvent.click(screen.getByRole("button", { name: "Save variation" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([{ title: "Podium waterproofing", description: "", occurred_on: "2026-12-14", type: "variation", reference: "EI-044", suggestion_id: "s1" }]);
  expect(await screen.findByText("At /?item=i1&event=e9")).toBeInTheDocument();
});

test("the person can say it's an event instead", async () => {
  const api = await openForm();
  await userEvent.click(screen.getByRole("radio", { name: /^An event/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([{ title: "Podium waterproofing", description: "", occurred_on: "2026-12-14", suggestion_id: "s1" }]);
});
