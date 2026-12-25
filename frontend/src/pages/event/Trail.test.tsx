import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { TimelineEntry } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { EventDetailPage } from "../EventDetailPage";
import { Route, Routes } from "react-router-dom";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());


const row = (overrides: Partial<TimelineEntry>): TimelineEntry => ({
  id: "x", kind: "email", date: "2026-12-15", title: "", body: "", responds_to_id: null, status: null, ...overrides,
});

function open(timeline: TimelineEntry[], extra: Record<string, unknown> = {}) {
  const api = stubApi({
    [`GET ${P}/events/e1/`]: { id: "e1", title: "Crane breakdown", description: "", status: "open", occurred_on: null, timeline, references: [] },
    [`GET ${P}/events/e1/published/`]: [],
    [`GET ${P}/events/e1/drafts/`]: [],
    [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    ...extra,
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  return api;
}

test("rows say sent or received, who, and milestones stand out", async () => {
  open([
    row({ id: "m1", kind: "milestone", title: "Effects ended", date: "2026-12-20" }),
    row({ id: "e1r", kind: "email", direction: "received", title: "TC-1 gearbox", party: "CraneServ" }),
  ]);
  await screen.findByText("from CraneServ");
  const rows = within(document.querySelector("ol.timeline") as HTMLElement);
  expect(rows.getByText("Milestone")).toHaveClass("kind-milestone");
  expect(rows.getByText("from CraneServ")).toBeInTheDocument();
});

test("a published document waits to be marked as sent, which you do yourself", async () => {
  const api = open([row({ id: "pub1", kind: "published", title: "Notice of claim: TC-1", publication_id: "pub1", document_kind: "notice" })], {
    [`POST ${P}/events/e1/sent/`]: { id: "s1" },
  });
  await userEvent.click(await screen.findByRole("button", { name: /Published, not marked as sent/ }));
  expect(screen.getByRole("link", { name: "Download" })).toHaveAttribute("href", "/published/pub1");
  const rows = within(document.querySelector("ol.timeline") as HTMLElement);
  await userEvent.click(rows.getByRole("button", { name: "Mark as sent" }));
  await userEvent.type(rows.getByLabelText("Sent to"), "Omar Haddad");
  await userEvent.click(rows.getByRole("button", { name: "Mark as sent" }));
  expect(api.sent(`POST ${P}/events/e1/sent/`)[0]).toMatchObject({ publication_id: "pub1", recipient: "Omar Haddad", method: "email", received_on: null });
});

test("a sent email can be marked as the notice", async () => {
  const api = open([row({ id: "s1", kind: "email", direction: "sent", title: "Notice TC-1", party: "Omar" })], {
    [`POST ${P}/events/e1/sent/`]: { id: "r1" },
  });
  await userEvent.click(await screen.findByRole("button", { name: /Notice TC-1/ }));
  const rows = within(document.querySelector("ol.timeline") as HTMLElement);
  await userEvent.click(rows.getByRole("button", { name: "Mark as a notice, claim, RFI, statement or invoice" }));
  await userEvent.click(rows.getByRole("button", { name: "Mark as sent" }));
  expect(api.sent(`POST ${P}/events/e1/sent/`)[0]).toMatchObject({ kind: "notice", item_id: "s1", sent_on: "2026-12-15" });
});

test("a milestone's date can be corrected", async () => {
  const api = open([row({ id: "m1", kind: "milestone", title: "Became aware", date: "2026-12-11" })], { [`PATCH ${P}/milestones/m1/`]: {} });
  await userEvent.click(await screen.findByRole("button", { name: /Became aware/ }));
  const date = screen.getAllByLabelText("Date").find((input) => (input as HTMLInputElement).value === "2026-12-11")!;
  await userEvent.clear(date);
  await userEvent.type(date, "2026-12-10");
  await userEvent.click(screen.getByRole("button", { name: "Correct date" }));
  expect(api.sent(`PATCH ${P}/milestones/m1/`)).toEqual([{ on_date: "2026-12-10" }]);
});
