import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { PaymentDetail, PaymentStep, SuggestionCard as Card } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { VARIATION, variationStep } from "../../test/variations";
import { Step } from "../event/EventNext";
import { PaymentNext } from "../payments/PaymentNext";
import { SuggestionCard } from "../today/SuggestionCard";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());
const card = (overrides: Partial<Card>): Card => ({
  id: "s1", type: "variation_answered", title: "Is this the Engineer's answer?", action: "Check and record it", small: false, reason: "It arrived after your price.", new_evidence: "",
  event: { id: "e1", title: "Rooftop plant move" }, issue_id: null, clause: null, changes: [], edits: [], edited: false, due_date: null, can_remind: true, remind_at: null, dismiss_reasons: [],
  sources: [{ item_id: "i1", title: "EI-038, our assessment", date: "2026-12-24", quote: "We assess this change at AED 205,000", link: "/events/e1?item=i1" }],
  form: { on: "2026-12-24", amount: "205000.00", days: 0, answer: "less", quote: "We assess this change at AED 205,000", lines: [], asked: { amount: 310000, days: 9 } }, ...overrides,
});
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("the Engineer's answer opens filled in from the email, and nothing's saved until you check it", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: {} });
  renderInProject(<SuggestionCard card={card({})} />);
  expect(screen.getByRole("link", { name: "Rooftop plant move" })).toHaveAttribute("href", "/events/e1");
  await press("Check and record it");
  expect(await screen.findByRole("radio", { name: /^Agreed for less/ })).toBeChecked();
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(205000);
  await userEvent.clear(screen.getByLabelText("Extra days (optional)"));
  await userEvent.type(screen.getByLabelText("Extra days (optional)"), "3");
  await press("Save");
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ form: { answer: "less", on: "2026-12-24", amount: "205000", days: "3" } }]);
});

test("a price the email doesn't give is asked for, never guessed", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: {} });
  renderInProject(<SuggestionCard here card={card({ type: "variation_priced", form: { on: "2026-11-12", amount: null, days: null, quote: "", lines: [] } })} />);
  await press("Check and record it");
  expect(screen.getByText(/doesn't clearly say how much/)).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Amount (optional)"), "310000");
  await press("Save");
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ form: { on: "2026-11-12", amount: "310000", days: "" } }]);
});

test("an event that reads like a change can become a variation, or not", async () => {
  const api = stubApi({ [`PATCH ${P}/events/e1/`]: {}, [`POST ${P}/events/e1/move-to-payment/`]: {} });
  renderInProject(<Step step={variationStep("is_variation", { title: "Is this a change to the work?" })} home="events/e1" />);
  await press("No");
  await press("Yes, it's a variation");
  expect(api.sent(`POST ${P}/events/e1/move-to-payment/`)).toEqual([{ stays_event: true }]);
  expect(api.sent(`PATCH ${P}/events/e1/`)).toEqual([{ type: "variation" }]);
});

test("an IPA can include what was agreed, and take it back out", async () => {
  const api = stubApi({ [`POST ${P}/events/e1/variation/payment/`]: VARIATION });
  const step = { ...variationStep("due"), kind: "variation", title: "Include the AED 205,000 agreed for “Rooftop plant move”?", payment: { id: "o1", title: "", month: "December" }, variation: { id: "v1", event_id: "e1", title: "Rooftop plant move" } } as unknown as PaymentStep;
  renderInProject(<ToastProvider><PaymentNext payment={{ id: "o1", next: [step], closed_on: null, dates: {} } as unknown as PaymentDetail} /></ToastProvider>);
  await press("It's in this IPA");
  await press("Undo");
  expect(api.sent(`POST ${P}/events/e1/variation/payment/`)).toEqual([{ payment_id: "o1", included: true, part: false }, { payment_id: "o1", included: false, part: false }]);
});

test("only part of it can be in this IPA, and a later one asks about the rest", async () => {
  const api = stubApi({ [`POST ${P}/events/e1/variation/payment/`]: VARIATION });
  const step = { ...variationStep("due"), kind: "variation", title: "Include more of the AED 205,000 agreed for “Rooftop plant move”?", payment: { id: "o1", title: "", month: "December" }, variation: { id: "v1", event_id: "e1", title: "Rooftop plant move", part_before: true } } as unknown as PaymentStep;
  renderInProject(<ToastProvider><PaymentNext payment={{ id: "o1", next: [step], closed_on: null, dates: {} } as unknown as PaymentDetail} /></ToastProvider>);
  expect(screen.getByRole("button", { name: "The rest is in this IPA" })).toBeInTheDocument();
  await press("Only part of it");
  expect(await screen.findByText("Part of it is in this IPA. The next one asks about the rest.")).toBeInTheDocument();
  expect(api.sent(`POST ${P}/events/e1/variation/payment/`)).toEqual([{ payment_id: "o1", included: true, part: true }]);
});
