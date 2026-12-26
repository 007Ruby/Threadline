import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { VariationDetail } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { PROJECT, renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { trailRow, VARIATION, variationStep } from "../../test/variations";
import { VariationPage } from "./VariationPage";

const P = "/api/projects/p1";
const V = `${P}/variations/v1`;
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const show = async (variation: Partial<VariationDetail> = {}, routes: Record<string, unknown> = {}, project = PROJECT) => {
  const api = stubApi({
    [`GET ${V}/`]: { ...VARIATION, ...variation }, [`GET ${V}/drafts/`]: [], [`GET ${V}/published/`]: [], [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    ...Object.fromEntries(["claim", "accept-rest", "price", "price-change", "answer", "answer-clear", "in-writing", "notice-needed", "payment", "close"].map((action) => [`POST ${V}/${action}/`, { ...VARIATION, event_id: "e9" }])), ...routes,
  });
  renderInProject(
    <ToastProvider><Routes><Route path="/variations/:variationId" element={<VariationPage />} /><Route path="*" element={<p>Another page</p>} /></Routes></ToastProvider>, "/variations/v1", project,
  );
  await screen.findByRole("heading", { level: 1 });
  return api;
};
const next = (...items: VariationDetail["next"]["items"]) => ({ next: { items, settled: [] } });
const press = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));

test("it says how far it's got and what each side said", async () => {
  await show();
  expect(screen.getByText("You asked for AED 310,000 and 9 days. The Engineer agreed AED 205,000 and no extra time.")).toBeInTheDocument();
  const steps = within(screen.getByRole("list", { name: "How far this variation has got" })).getAllByRole("listitem").map((step) => step.textContent);
  expect(steps[0]).toContain("Instructed");
  expect(steps[2]).toMatch(/Not agreed.*24 December.*Done/);
  expect(steps[3]).toMatch(/Added to a payment.*Once the work is done.*Not done/);
});

test("when they don't agree, claiming the rest opens its event", async () => {
  const api = await show(next(variationStep("difference", { paid_anyway: "205000.00" })));
  expect(screen.getByText(/you can still be paid the AED 205,000 they agreed/)).toBeInTheDocument();
  await press("Claim the rest");
  expect(await screen.findByText("Another page")).toBeInTheDocument();
  expect(api.sent(`POST ${V}/claim/`)).toEqual([{}]);
});

test("or you accept it, with a way back", async () => {
  const api = await show(next(variationStep("difference")));
  await press("Accept their answer");
  await press("Undo");
  expect(api.sent(`POST ${V}/accept-rest/`)).toEqual([{ accepted: true }, { accepted: false }]);
});

test("or you send a new price, starting from the last one", async () => {
  const api = await show(next(variationStep("difference")));
  await press("Send a new price");
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(310000);
  await userEvent.clear(screen.getByLabelText("Amount (optional)"));
  await userEvent.type(screen.getByLabelText("Amount (optional)"), "250000");
  await press("Save");
  expect(api.sent(`POST ${V}/price/`)).toEqual([{ sent_on: "2026-12-26", amount: "250000", days: "9" }]);
});

test("a notice opens its event with the draft started, or isn't needed", async () => {
  const api = await show(next(variationStep("protect")), { [`POST ${P}/events/e9/drafts/`]: { id: "d1" } });
  expect(screen.getByRole("button", { name: "What's a notice?" })).toBeInTheDocument();
  await press("Not needed");
  await press("Write a notice");
  await screen.findByText("Another page");
  expect(api.sent(`POST ${V}/notice-needed/`)).toEqual([{ needed: false }]);
  expect(api.sent(`POST ${P}/events/e9/drafts/`)).toEqual([{ kind: "notice" }]);
});

test("the Engineer's answer is recorded where it's waited for", async () => {
  const api = await show({ answer: null, agreed: { amount: null, days: null, on: null }, ...next(variationStep("reply", { holder: "engineer" })) });
  await press("They've answered");
  await press("Save");
  expect(api.sent(`POST ${V}/answer/`)).toEqual([{ answer: "agreed", answered_on: "2026-12-26", amount: "310000", days: "9" }]);
});

test("a published price is marked as sent with its figures", async () => {
  const api = await show(next(variationStep("price", { document: "price", progress: { state: "published", publication_id: "pub1" } })));
  expect(screen.getByRole("link", { name: "Open the price" })).toHaveAttribute("href", "/published/pub1");
  await press("I've sent it");
  await press("Save");
  expect(api.sent(`POST ${V}/price/`)).toEqual([{ sent_on: "2026-12-26", amount: "", days: "", publication_id: "pub1" }]);
});

test("a verbal instruction can be confirmed, or marked as in writing", async () => {
  const api = await show({ in_writing: false, ...next(variationStep("instruction", { document: "confirmation" })) });
  expect(screen.getByRole("button", { name: "Write the confirmation" })).toBeInTheDocument();
  expect(screen.getByText("Told verbally")).toBeInTheDocument();
  await press("It's in writing now");
  expect(api.sent(`POST ${V}/in-writing/`)).toEqual([{ in_writing: true }]);
});

test("the price and the answer are corrected on their own rows", async () => {
  const price = { kind: "email" as const, direction: "sent" as const, sent_as: { sent_id: "s1", document_kind: "price", document_label: "Price and time", recipient: "", method: "Email", received_on: null, publication_id: null } };
  const api = await show({ timeline: [trailRow({ milestone_kind: "variation_less" }), trailRow({ id: "r2", title: "Our price", ...price }), trailRow({ id: "r3", title: "First price", ...price })] as VariationDetail["timeline"] });
  await press(/Not agreed/);
  await press("Change the answer");
  await press("They haven't answered yet. Take it off.");
  await press(/Our price/);
  await press("Change the price");
  await press("Save changes");
  expect(api.sent(`POST ${V}/answer-clear/`)).toHaveLength(1);
  expect(api.sent(`POST ${V}/price-change/`)).toEqual([{ sent_on: "2026-11-12", amount: "310000", days: "9" }]);
  await press(/First price/);
  expect(screen.getAllByRole("button", { name: "Change the price" })).toHaveLength(1); // An earlier price is history.
});

test("decisions made earlier can be taken back", async () => {
  const api = await show({ rest_accepted: true, payment: { id: "o1", month: "October 2026" } });
  await press("Change your mind");
  await press("Take it out");
  expect(api.sent(`POST ${V}/accept-rest/`)).toEqual([{ accepted: false }]);
  expect(api.sent(`POST ${V}/payment/`)).toEqual([{ payment_id: "o1", included: false }]);
});

test("its details can be changed, and in writing is saved only when it changed", async () => {
  const api = await show({}, { [`PATCH ${V}/`]: VARIATION });
  await press("Change details");
  await userEvent.type(screen.getByLabelText("What's changing"), " again");
  await press("Save");
  expect(api.sent(`PATCH ${V}/`)).toEqual([{ title: "Rooftop plant move again", reference: "EI-038", description: "Move the plant to Building C.", instructed_on: "2026-11-09" }]);
  expect(api.sent(`POST ${V}/in-writing/`)).toEqual([]);
});

test("its claim is linked, and one in the Bin can only be read", async () => {
  await show({ event: { id: "e9", title: "Rooftop plant move: claim" }, binned: true });
  expect(screen.getByRole("link", { name: "Rooftop plant move: claim" })).toHaveAttribute("href", "/events/e9");
  expect(screen.getByRole("button", { name: "Restore" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "What's next" })).not.toBeInTheDocument();
});
