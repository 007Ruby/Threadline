import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";

afterEach(() => vi.unstubAllGlobals());

test("the event page keeps records and due dates, without the fact sheet, evidence check or old claim export", async () => {
  stubApi({
    "GET /api/projects/p1/events/e1/": {
      id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", binned_at: null,
      timeline: [{ id: "i1", kind: "email", date: "2026-12-10", title: "Site report", body: "", responds_to_id: null, status: null, direction: "received", also_in: [] }],
    },
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
  expect((await screen.findAllByText("Site report")).length).toBeGreaterThan(0);
  expect(screen.getByText("Add a due date")).toBeInTheDocument();
  for (const gone of ["Fact sheet", "Evidence", "Claims and RFIs"]) {
    expect(screen.queryByRole("region", { name: gone })).not.toBeInTheDocument();
  }
  expect(screen.queryByRole("button", { name: /^Export claim|Find facts|Check evidence/ })).not.toBeInTheDocument();
});
