import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { Fact } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";

const P = "/api/projects/p1";
const fact = (id: string, extra: Partial<Fact>): Fact => ({
  id, kind: "cost", label: "Pump hire cost", value: "AED 50,400", quote: "AED 50,400 plus VAT", status: "suggested",
  item_id: "i1", item_title: "Invoice INV-2291", date: null, number: "50400.00", currency: "AED", ...extra,
});
const EVENT = (facts: Fact[], binned = false) => ({
  id: "e1", title: "Groundwater", description: "", occurred_on: null, status: "open", binned_at: binned ? "2026-12-17T00:00:00Z" : null, facts,
  timeline: [{ id: "i1", kind: "email", date: "2026-12-10", title: "Invoice INV-2291", body: "", responds_to_id: null, status: null, direction: "received", also_in: [] }],
});

afterEach(() => vi.unstubAllGlobals());

function renderEvent() {
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1");
}

test("the fact sheet groups facts, totals confirmed costs and counts what's left to review", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT([
    fact("f1", { status: "confirmed" }),
    fact("f2", { label: "Settlement tank", value: "AED 1,600", number: "1600.00", status: "confirmed" }),
    fact("f3", { kind: "duration", label: "Hire period", value: "21 days", number: "21.00", currency: "DAY" }),
    fact("f4", { kind: "date", label: "Hire began", value: "19 Nov 2026", number: null, currency: "", date: "2026-11-19" }),
  ]) });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  expect(within(sheet).getByText("Confirmed costs AED 52,000 · 2 facts to review")).toBeInTheDocument();
  expect(within(sheet).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Dates", "Costs", "Durations"]);
});

test("a suggested fact is confirmed or dismissed, and its quote and record are one click away", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT([fact("f1", {})]), [`POST ${P}/facts/f1/`]: fact("f1", { status: "confirmed" }) });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  await userEvent.click(within(sheet).getByRole("button", { name: "Quote" }));
  expect(within(sheet).getByText("“AED 50,400 plus VAT”")).toBeInTheDocument();
  await userEvent.click(within(sheet).getByRole("button", { name: "Invoice INV-2291" }));
  expect(document.getElementById("item-i1")).toHaveClass("highlighted");
  await userEvent.click(within(sheet).getByRole("button", { name: "Confirm" }));
  expect(api.sent(`POST ${P}/facts/f1/`)).toEqual([{ status: "confirmed" }]);
});

test("dismissed facts hide until asked for, and confirmed ones can be undone", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT([fact("f1", { status: "confirmed" }), fact("f2", { label: "Wrong", status: "dismissed" })]), [`POST ${P}/facts/f1/`]: {} });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  expect(within(sheet).queryByText("Wrong")).not.toBeInTheDocument();
  await userEvent.click(within(sheet).getByRole("button", { name: "Show 1 dismissed" }));
  expect(within(sheet).getByText("Wrong")).toBeInTheDocument();
  await userEvent.click(within(sheet).getAllByRole("button", { name: "Undo" })[0]!);
  expect(api.sent(`POST ${P}/facts/f1/`)).toEqual([{ status: "suggested" }]);
});

test("find facts reads the records", async () => {
  const api = stubApi({ [`GET ${P}/events/e1/`]: EVENT([]), [`POST ${P}/events/e1/facts/find/`]: { found: 3 } });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  expect(within(sheet).getByText(/No facts yet/)).toBeInTheDocument();
  await userEvent.click(within(sheet).getByRole("button", { name: "Find facts" }));
  expect(await within(sheet).findByText("Found 3 new facts.")).toBeInTheDocument();
  expect(api.sent(`POST ${P}/events/e1/facts/find/`)).toHaveLength(1);
});

test("a binned event shows its facts without actions", async () => {
  stubApi({ [`GET ${P}/events/e1/`]: EVENT([fact("f1", {})], true) });
  renderEvent();
  const sheet = await screen.findByRole("region", { name: "Fact sheet" });
  expect(within(sheet).getByText("Pump hire cost")).toBeInTheDocument();
  expect(within(sheet).queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
  expect(within(sheet).queryByRole("button", { name: "Find facts" })).not.toBeInTheDocument();
});
