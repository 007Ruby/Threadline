import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { sampleDraft } from "../test/drafts";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";

afterEach(() => vi.unstubAllGlobals());

const EVENT = { id: "e1", title: "Crane breakdown", description: "", occurred_on: null, status: "open", binned_at: null, timeline: [] };
const open = () =>
  renderInProject(
    <Routes>
      <Route path="/events/:eventId" element={<EventDetailPage />} />
      <Route path="/drafts/:draftId" element={<p>Draft page</p>} />
    </Routes>,
    "/events/e1",
  );

test("Write claim starts a claim and opens it straight away", async () => {
  const api = stubApi({
    "GET /api/projects/p1/events/e1/": EVENT,
    "GET /api/projects/p1/events/e1/drafts/": [],
    "POST /api/projects/p1/events/e1/drafts/": sampleDraft({ status: "writing" }),
  });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Write claim" }));
  expect(api.sent("POST /api/projects/p1/events/e1/drafts/")).toEqual([{ kind: "claim", required_item_ids: [] }]);
  expect(await screen.findByText("Draft page")).toBeInTheDocument();
});

test("Write RFI starts an RFI", async () => {
  const api = stubApi({
    "GET /api/projects/p1/events/e1/": EVENT,
    "GET /api/projects/p1/events/e1/drafts/": [],
    "POST /api/projects/p1/events/e1/drafts/": sampleDraft({ kind: "rfi" }),
  });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Write RFI" }));
  expect(api.sent("POST /api/projects/p1/events/e1/drafts/")).toEqual([{ kind: "rfi", required_item_ids: [] }]);
});

test("your saved claims and RFIs are listed, private to you", async () => {
  stubApi({
    "GET /api/projects/p1/events/e1/": EVENT,
    "GET /api/projects/p1/events/e1/drafts/": [
      { id: "d1", kind: "claim", title: "Claim: TC-1 breakdown", status: "ready", created_at: "2026-12-14T08:00:00Z", follow_up: false, item_id: null },
      { id: "d2", kind: "rfi", title: "", status: "writing", created_at: "2026-12-15T08:00:00Z", follow_up: false, item_id: null },
    ],
  });
  open();
  const list = await screen.findByRole("region", { name: "Notices, claims, RFIs and responses" });
  expect(screen.getByRole("link", { name: "Claim: TC-1 breakdown" })).toHaveAttribute("href", "/drafts/d1");
  expect(screen.getByRole("link", { name: "Untitled RFI" })).toHaveAttribute("href", "/drafts/d2");
  expect(list).toHaveTextContent("Only you can see these.");
});

test("a binned event offers no writing", async () => {
  stubApi({ "GET /api/projects/p1/events/e1/": { ...EVENT, binned_at: "2026-12-16T00:00:00Z" }, "GET /api/projects/p1/events/e1/drafts/": [] });
  open();
  await screen.findByRole("heading", { name: "Crane breakdown" });
  expect(screen.queryByRole("button", { name: "Write claim" })).not.toBeInTheDocument();
});
