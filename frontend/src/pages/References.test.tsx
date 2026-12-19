import { screen, within } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const item = (extra: Partial<Item>): Item => ({
  id: "a", type: "manual", title: "Proposal for EI-047", body: "Chasing.", occurred_on: "2026-12-10", added_at: "", event_id: null,
  event_title: null, tab: "action", email: null, suggestion: null, ...extra,
});

test("an open item lists the references found in it", async () => {
  stubApi({ [`GET ${P}/items/`]: [item({ references: ["EI-047", "RFI-112"] })], [`GET ${P}/events/`]: [], [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 } });
  renderInProject(<InboxPage />, "/?item=a");
  const refs = await screen.findByLabelText("References");
  expect(within(refs).getAllByText(/EI-047|RFI-112/).map((chip) => chip.textContent)).toEqual(["EI-047", "RFI-112"]);
});

test("items without references show none", async () => {
  stubApi({ [`GET ${P}/items/`]: [item({ references: [] })], [`GET ${P}/events/`]: [], [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 } });
  renderInProject(<InboxPage />, "/?item=a");
  await screen.findByText("Chasing.");
  expect(screen.queryByLabelText("References")).not.toBeInTheDocument();
});

test("an event shows every reference across its records", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: { id: "e1", title: "Lobby floor change", description: "", occurred_on: null, status: "open", timeline: [], references: ["EI-047", "Drawing ID-410"] } });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  const refs = await screen.findByLabelText("References");
  expect(refs).toHaveTextContent("EI-047");
  expect(refs).toHaveTextContent("Drawing ID-410");
});
