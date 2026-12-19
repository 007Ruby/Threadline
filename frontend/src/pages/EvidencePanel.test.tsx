import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { EvidenceCheck } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";

const P = "/api/projects/p1";
const CHECK: EvidenceCheck = {
  checked_at: "2026-12-17T09:30:00Z", summary: "Notice is in; costs are thin.",
  needs: [
    { need: "Notice of claim", status: "on_file", why: "Sent 20 Nov.", clause: "GC 20.2.1", records: [{ id: "i1", title: "Notice of claim" }] },
    { need: "Daily pumping logs", status: "missing", why: "None filed.", clause: "", records: [] },
    { need: "Pump hire invoices", status: "partial", why: "One of three.", clause: "", records: [] },
  ],
};
const EVENT = (check: EvidenceCheck | null, binned = false) => ({
  id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", binned_at: binned ? "2026-12-17T00:00:00Z" : null,
  evidence_check: check,
  timeline: [{ id: "i1", kind: "email", date: "2026-11-20", title: "Notice of claim", body: "", responds_to_id: null, status: null, direction: "sent", also_in: [] }],
});

afterEach(() => vi.unstubAllGlobals());

function renderEvent() {
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
}

test("the latest check lists gaps first, with the records and clause behind each need", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT(CHECK) });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Evidence" });
  expect(within(panel).getByText(/^2 gaps · checked/)).toBeInTheDocument();
  expect(within(panel).getByText("Notice is in; costs are thin.")).toBeInTheDocument();
  expect(within(panel).getAllByRole("listitem").map((li) => li.querySelector(".fact-label")?.textContent))
    .toEqual(["Daily pumping logs", "Pump hire invoices", "Notice of claim"]);
  expect(within(panel).getByText("Required by GC 20.2.1")).toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "Notice of claim" }));
  expect(document.getElementById("item-i1")).toHaveClass("highlighted");
});

test("an unchecked event can be checked", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT(null), [`POST ${P}/events/e1/evidence-check/`]: CHECK });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Evidence" });
  expect(within(panel).getByText(/Not checked yet/)).toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "Check evidence" }));
  expect(api.sent(`POST ${P}/events/e1/evidence-check/`)).toHaveLength(1);
});

test("a binned event shows its last check without a button", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT(CHECK, true) });
  renderEvent();
  const panel = await screen.findByRole("region", { name: "Evidence" });
  expect(within(panel).getByText("Daily pumping logs")).toBeInTheDocument();
  expect(within(panel).queryByRole("button", { name: /Check/ })).not.toBeInTheDocument();
});
