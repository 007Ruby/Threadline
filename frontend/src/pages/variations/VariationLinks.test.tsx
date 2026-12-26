import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { TodayItem } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { trailRow } from "../../test/variations";
import { BinPage } from "../BinPage";
import { homeOf } from "../drafting/DraftPage";
import { EventDetailPage } from "../EventDetailPage";
import { homeLink } from "../sources/links";
import { TodayPage } from "../today/TodayPage";
import { Trail } from "../trail/Trail";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());
const REF = { id: "f1", title: "Rooftop plant move", variation_id: "v1" };
const Where = () => <p>At {useLocation().pathname}{useLocation().search}</p>;

test("a link leads to the event, payment or variation, at the record it's about", () => {
  expect([homeLink({ id: "e1" }), homeLink({ id: "f", payment_id: "o1" }, "i1"), homeLink(REF, "i1")]).toEqual(["/events/e1", "/payments?payment=o1&item=i1", "/variations/v1?item=i1"]);
  expect(homeOf(REF)).toEqual({ list: { label: "Variations", to: "/variations" }, page: { label: "Rooftop plant move", to: "/variations/v1" } });
});

test("an older link to a variation's file opens the variation", async () => {
  stubApi({ [`GET ${P}/events/f1/`]: REF });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /><Route path="*" element={<Where />} /></Routes>, "/events/f1?item=i1");
  expect(await screen.findByText("At /variations/v1?item=i1")).toBeInTheDocument();
});

test("a claim says which variation it came from", async () => {
  stubApi({
    [`GET ${P}/events/e9/`]: { id: "e9", title: "Plant move: claim", description: "", occurred_on: null, status: "open", timeline: [], came_from: { kind: "variation", title: "Rooftop plant move", link: "/variations/v1" } },
    [`GET ${P}/events/e9/next/`]: { items: [], settled: [] }, [`GET ${P}/events/e9/drafts/`]: [], [`GET ${P}/events/e9/published/`]: [],
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e9");
  expect((await screen.findByRole("link", { name: "Rooftop plant move" })).closest("p")).toHaveTextContent("Came from the variation Rooftop plant move");
});

test("a record filed in both places links to the variation", () => {
  renderInProject(<Trail entries={[trailRow({ also_in: [REF] })]} home="events/e9" documents={{}} markLabel="" target={null} />);
  expect(screen.getByRole("link", { name: "Rooftop plant move" })).toHaveAttribute("href", "/variations/v1?item=r1");
});

test("Today opens the variation that needs you", async () => {
  const item: TodayItem = { id: "n1", title: "Rooftop plant move: not agreed", text: "You're apart.", due_date: null, overdue: false, more: 0, variation: { id: "v1", title: "Rooftop plant move" } };
  stubApi({ [`GET ${P}/today/`]: { items: [item], shown: 5, small: [], asked: [] } });
  renderInProject(<TodayPage />);
  const link = await screen.findByRole("link", { name: "Open Rooftop plant move" });
  expect(link).toHaveAttribute("href", "/variations/v1");
  expect(link).toHaveTextContent("Open the variation");
});

test("the Bin says which rows are variations, and restores them", async () => {
  const api = stubApi({
    [`GET ${P}/bin/`]: { can_restore: true, items: [], events: [{ ...REF, binned_at: "2026-12-17T09:00:00Z", binned_by: "Ruby", item_count: 1 }] }, [`POST ${P}/events/f1/restore/`]: {},
  });
  renderInProject(<BinPage />);
  expect(await screen.findByRole("heading", { name: "Events and variations" })).toBeInTheDocument();
  expect(screen.getByText(/^Variation · 1 record/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Restore" }));
  expect(api.sent(`POST ${P}/events/f1/restore/`)).toHaveLength(1);
});
