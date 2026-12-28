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
  suggestion: { id: "s1", type: "new_event", cause: "variation", cause_label: "Variation", cause_quote: "change the membrane", in_writing: false, reason: "It tells you to change the membrane.", event_id: null, event_title: null, title: "Podium waterproofing", description: "", occurred_on: "2026-12-14" },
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
  expect(screen.getByRole("radio", { name: /^Variation/ })).toBeChecked();
  expect(screen.getByRole("radio", { name: "Verbally" })).toBeChecked();
  expect(screen.getByLabelText(/When were you told\?/)).toHaveValue("2026-12-14");
  expect(screen.getByRole("status")).toHaveTextContent("First step: confirm the instruction in writing.");
  expect(screen.getByLabelText("Its number (optional)")).toHaveValue("EI-044");
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([{ title: "Podium waterproofing", description: "", occurred_on: "2026-12-14", type: "variation", reference: "EI-044", in_writing: false, began: "instructed", instructed_on: "2026-12-14", suggestion_id: "s1" }]);
  expect(await screen.findByText("At /?item=i1&event=e9")).toBeInTheDocument();
});

test("the person can say something else caused it", async () => {
  const api = await openForm();
  await userEvent.click(screen.getByRole("radio", { name: /^Information delay/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save event" }));
  expect(api.sent(`POST ${P}/events/`)).toEqual([{ title: "Podium waterproofing", description: "", type: "information_delay", occurred_on: "2026-12-14", aware_on: "2026-12-14", suggestion_id: "s1" }]);
});
