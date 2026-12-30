import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { NextStep, TimelineEntry, VariationDetails } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { chooseMore, openMore } from "../../test/more";
import { stubApi } from "../../test/stubApi";
import { CHANGE_EVENT, trailRow, VARIATION, variationStep } from "../../test/variations";
import { EventDetailPage } from "../EventDetailPage";

const P = "/api/projects/p1";
const E = `${P}/events/e1`;
const V = `${E}/variation`;
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date(2026, 11, 26, 9));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const show = async (variation: Partial<VariationDetails> = {}, steps: NextStep[] = [], routes: Record<string, unknown> = {}, timeline: TimelineEntry[] = []) => {
  const api = stubApi({
    [`GET ${E}/`]: { ...CHANGE_EVENT, timeline, variation: { ...VARIATION, ...variation } }, [`GET ${E}/next/`]: { items: steps, settled: [] },
    [`GET ${E}/drafts/`]: [], [`GET ${E}/published/`]: [], [`GET ${P}/contract-dates/`]: { dates: [], can_edit: true },
    ...Object.fromEntries(["claim", "accept-rest", "price", "price-change", "answer", "answer-clear", "in-writing", "payment"].map((action) => [`POST ${V}/${action}/`, VARIATION])), ...routes,
  });
  renderInProject(<ToastProvider><Routes><Route path="/events/:eventId" element={<EventDetailPage />} /><Route path="*" element={<p>Another page</p>} /></Routes></ToastProvider>, "/events/e1");
  await screen.findByRole("heading", { name: "Rooftop plant move" });
  if (steps[0]) await screen.findByRole("heading", { name: steps[0].title });
  return api;
};
const press = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));

test("it says what each side said, and what the letters call it", async () => {
  await show();
  expect(screen.getByText("You asked for AED 310,000 and 9 days. The Engineer agreed AED 205,000 and no extra time.")).toBeInTheDocument();
  expect(screen.getByText("EI-038")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Price and time" })).toBeInTheDocument();
});

test("when they don't agree, claiming the rest stays on this event", async () => {
  const api = await show({}, [variationStep("difference", { paid_anyway: "205000.00" })]);
  expect(screen.getByText(/you can still be paid the AED 205,000 they agreed/)).toBeInTheDocument();
  await press("Claim the rest");
  expect(api.sent(`POST ${V}/claim/`)).toEqual([{}]);
});

test("or you accept it, with a way back", async () => {
  const api = await show({}, [variationStep("difference")]);
  await press("Accept their answer");
  await press("Undo");
  expect(api.sent(`POST ${V}/accept-rest/`)).toEqual([{ accepted: true }, { accepted: false }]);
});

test("or you send a new price, starting from the last one", async () => {
  const api = await show({}, [variationStep("difference")]);
  await press("Send a new price");
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(310000);
  await userEvent.clear(screen.getByLabelText("Amount (optional)"));
  await userEvent.type(screen.getByLabelText("Amount (optional)"), "250000");
  await press("Save");
  expect(api.sent(`POST ${V}/price/`)).toEqual([{ sent_on: "2026-12-26", amount: "250000", days: "9" }]);
});

test("a notice is started here, or isn't needed", async () => {
  const api = await show({}, [variationStep("protect", { document: "notice" })], { [`POST ${E}/drafts/`]: { id: "d1" }, [`PATCH ${E}/`]: {} });
  const box = within(screen.getByRole("region", { name: "What's next" }));
  expect(box.getByRole("button", { name: "What's a notice?" })).toBeInTheDocument();
  await chooseMore("Not needed", box);
  await userEvent.click(box.getByRole("button", { name: "Write the notice" }));
  await screen.findByText("Another page");
  expect(api.sent(`PATCH ${E}/`)).toEqual([{ notice_not_needed: true }]);
  expect(api.sent(`POST ${E}/drafts/`)).toEqual([{ kind: "notice" }]);
});

test("the Engineer's answer is recorded where it's waited for", async () => {
  const api = await show({ answer: null, agreed: { amount: null, days: null, on: null } }, [variationStep("reply", { holder: "engineer" })]);
  await press("They've answered");
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.click(screen.getByRole("radio", { name: /^Agreed, with/ }));
  await press("Save");
  expect(api.sent(`POST ${V}/answer/`)).toEqual([{ answer: "agreed", answered_on: "2026-12-26", amount: "310000", days: "9" }]);
});

test("a published price is marked as sent with its figures", async () => {
  const api = await show({}, [variationStep("price", { document: "price", progress: { state: "published", publication_id: "pub1" } })]);
  expect(screen.getByRole("link", { name: "Open the price" })).toHaveAttribute("href", "/published/pub1");
  await press("I've sent it");
  await press("Save");
  expect(api.sent(`POST ${V}/price/`)).toEqual([{ sent_on: "2026-12-26", amount: "", days: "", publication_id: "pub1" }]);
});

test("a verbal instruction can be confirmed, or marked as in writing", async () => {
  const api = await show({ in_writing: false }, [variationStep("instruction", { document: "confirmation" })]);
  expect(screen.getByRole("button", { name: "Write the confirmation" })).toBeInTheDocument();
  await chooseMore("It's in writing now");
  expect(api.sent(`POST ${V}/in-writing/`)).toEqual([{ in_writing: true }]);
});

test("the price and the answer are corrected on their own rows", async () => {
  const price = { kind: "email" as const, direction: "sent" as const, sent_as: { sent_id: "s1", document_kind: "price", document_label: "Price and time", recipient: "", method: "Email", received_on: null, publication_id: null } };
  const api = await show({}, [], {}, [trailRow({ milestone_kind: "variation_less" }), trailRow({ id: "r2", title: "Our price", ...price }), trailRow({ id: "r3", title: "First price", ...price })]);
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

test("an IPA that asked for part of it can be taken back by itself", async () => {
  const api = await show({ part_payments: [{ id: "o9", month: "October 2026" }], payment: { id: "o1", month: "November 2026" } });
  expect(screen.getByText(/^The rest of its money is in/)).toHaveTextContent("November 2026's IPA");
  await userEvent.click(within(screen.getByText(/^Part of its money was in/)).getByRole("button", { name: "Take it out" }));
  expect(api.sent(`POST ${V}/payment/`)).toEqual([{ payment_id: "o9", included: false }]);
});

test("its details can be changed, and in writing is saved only when it changed", async () => {
  const api = await show({}, [], { [`PATCH ${V}/`]: VARIATION });
  await press("Change details");
  await userEvent.type(screen.getByLabelText("What's changing"), " again");
  await press("Save");
  expect(api.sent(`PATCH ${V}/`)).toEqual([{ title: "Rooftop plant move again", reference: "EI-038", description: "Move the plant to Building C.", instructed_on: "2026-11-09" }]);
  expect(api.sent(`POST ${V}/in-writing/`)).toEqual([]);
});

test("when they say it isn't a variation, you claim it, keep talking or accept", async () => {
  const none = { answer: "not_variation" as const, agreed: { amount: null, days: null, on: "2026-12-24" } };
  const api = await show(none, [variationStep("not_variation")]);
  expect(screen.getByText(/The Engineer says it isn't a variation\./)).toBeInTheDocument();
  await press("Keep talking");
  await press("Undo");
  await press("Accept their answer");
  await press("Claim it");
  expect(api.sent(`POST ${V}/answer/`)).toEqual([{ answer: "discussing", answered_on: "2026-12-26" }, { answer: "not_variation", answered_on: "2026-12-24" }]);
  expect(api.sent(`POST ${V}/accept-rest/`)).toEqual([{ accepted: true }]);
  expect(api.sent(`POST ${V}/claim/`)).toEqual([{}]);
});

test("a cancelled change asks if it already cost you anything", async () => {
  const api = await show({ answer: "cancelled", agreed: { amount: null, days: null, on: "2026-12-24" } }, [variationStep("cancelled")]);
  await press("No, it didn't");
  await press("Yes, claim it");
  expect(api.sent(`POST ${V}/accept-rest/`)).toEqual([{ accepted: true }]);
  expect(api.sent(`POST ${V}/claim/`)).toEqual([{}]);
});

test("while it's still being discussed, you can send a new price", async () => {
  await show({ answer: null, stage: "answer" }, [variationStep("reply", { holder: "engineer", talking: true })]);
  await chooseMore("Send a new price");
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(310000);
});

test("an answer can come before you've sent a price", async () => {
  const api = await show({ answer: null, stage: "price" }, [variationStep("price", { document: "price" }), variationStep("instruction", { document: "confirmation" })]);
  // Only the price can be answered, so only it offers that.
  const [price, instruction] = screen.getAllByRole("article").map((item) => within(item));
  await openMore(instruction!);
  expect(instruction!.queryByRole("button", { name: "They've already answered" })).not.toBeInTheDocument();
  await chooseMore("They've already answered", price);
  await userEvent.click(screen.getByRole("radio", { name: /^It's a variation, but don't do it/ }));
  await press("Save");
  expect(api.sent(`POST ${V}/answer/`)).toEqual([{ answer: "cancelled", answered_on: "2026-12-26", amount: "", days: "" }]);
});

test("they accept it's a change and ask for a proposal", async () => {
  const api = await show({ stage: "accepted", answer: null, asked: { amount: null, days: null, on: null } }, [variationStep("accepted")]);
  await press("They've replied");
  await userEvent.click(screen.getByRole("radio", { name: /^Yes, send a proposal/ }));
  await press("Save");
  expect(api.sent(`POST ${V}/answer/`)[0]).toMatchObject({ answer: "proposal" });
});

test("an agreed change with no order asks only for the order", async () => {
  const api = await show({ stage: "statement", answer: "agreed" }, [variationStep("order")]);
  await press("They've sent it");
  await userEvent.type(screen.getByLabelText("Order number"), "VO-07");
  await press("Save");
  expect(screen.queryByRole("radio", { name: /^Not a variation/ })).not.toBeInTheDocument();
  expect(api.sent(`POST ${V}/answer/`)[0]).toMatchObject({ answer: "order", number: "VO-07", amount: "205000" });
});
