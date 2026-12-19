import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Draft, PublishedDocument } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";

const P = "/api/projects/p1";
const DRAFT: Draft = {
  id: "d1", kind: "claim", title: "Groundwater claim", body: "Water was found [S1].", updated_at: "2026-12-17T09:00:00Z",
  sources: { S1: { id: "i1", title: "Site report" } }, document_id: null, versions: 0,
};
const PUBLISHED: PublishedDocument = {
  id: "doc1", title: "Crane RFI",
  versions: [
    { version: 2, kind: "rfi", body: "Please confirm [S1].", published_at: "2026-12-16T09:00:00Z", published_by: "Ruby", sources: { S1: { id: "i1", title: "TC-1 out of service" } } },
    { version: 1, kind: "rfi", body: "Please advise.", published_at: "2026-12-15T09:00:00Z", published_by: "Ruby", sources: {} },
  ],
};
const EVENT = (published: PublishedDocument[] = [], binned = false) => ({
  id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", binned_at: binned ? "2026-12-17T00:00:00Z" : null,
  published, timeline: [{ id: "i1", kind: "email", date: "2026-12-10", title: "Site report", body: "", responds_to_id: null, status: null, direction: "received", also_in: [] }],
});

afterEach(() => vi.unstubAllGlobals());

function renderEvent() {
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
}

test("published documents show their latest version, cited records and earlier versions", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT([PUBLISHED]), [`GET ${P}/events/e1/drafts/`]: [] });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Claims and RFIs" });
  expect(within(panel).getByText("v2 · published 16 Dec 2026 by Ruby")).toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "Read" }));
  await userEvent.click(within(panel).getByRole("button", { name: "[S1]" }));
  expect(document.getElementById("item-i1")).toHaveClass("highlighted");
  expect(within(panel).getByText("Earlier versions")).toBeInTheDocument();
});

test("the AI drafts a claim that only you see, and problems are shown before publishing", async () => {
  const api = stubApi({
    [`GET ${P}/events/e1/`]: EVENT(),
    [`GET ${P}/events/e1/drafts/`]: [DRAFT],
    [`POST ${P}/events/e1/drafts/`]: DRAFT,
    [`GET ${P}/drafts/d1/`]: { ...DRAFT, problems: ["It contains text from your private record “Pumping logs”: “rate aed 1,950 a day…”. Remove it to publish."] },
  });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Claims and RFIs" });
  await userEvent.click(within(panel).getByRole("button", { name: "Draft a claim" }));
  expect(api.sent(`POST ${P}/events/e1/drafts/`)).toEqual([{ kind: "claim", write: true }]);
  expect(await within(panel).findByText(/Only you can see this draft until you publish it/)).toBeInTheDocument();
  expect(within(panel).getByRole("note")).toHaveTextContent("Before you can publish:");
  expect(within(panel).getByRole("note")).toHaveTextContent("your private record “Pumping logs”");
  expect(within(panel).getByText("🔒 Your draft")).toBeInTheDocument();
});

test("publishing saves the text first, then publishes", async () => {
  const api = stubApi({
    [`GET ${P}/events/e1/`]: EVENT(),
    [`GET ${P}/events/e1/drafts/`]: [DRAFT],
    [`GET ${P}/drafts/d1/`]: { ...DRAFT, problems: [] },
    [`PATCH ${P}/drafts/d1/`]: DRAFT,
    [`POST ${P}/drafts/d1/publish/`]: { ...DRAFT, published_version: 1 },
  });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Claims and RFIs" });
  await userEvent.click(await within(panel).findByRole("button", { name: "Open" }));
  const text = await within(panel).findByLabelText(/Text \(cite records/);
  await userEvent.type(text, " More.");
  await userEvent.click(within(panel).getByRole("button", { name: "Publish to the event" }));
  expect(api.sent(`PATCH ${P}/drafts/d1/`)).toEqual([{ title: "Groundwater claim", body: "Water was found [S1]. More." }]);
  expect(api.sent(`POST ${P}/drafts/d1/publish/`)).toHaveLength(1);
  expect(await screen.findByText("Published version 1. Everyone on the project can see it.")).toBeInTheDocument();
});

test("a binned event shows published work but no drafting", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT([PUBLISHED], true), [`GET ${P}/events/e1/drafts/`]: [DRAFT] });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Claims and RFIs" });
  expect(within(panel).getByText("Crane RFI")).toBeInTheDocument();
  expect(within(panel).queryByRole("button", { name: "Draft a claim" })).not.toBeInTheDocument();
  expect(within(panel).queryByText("Groundwater claim")).not.toBeInTheDocument();
});
