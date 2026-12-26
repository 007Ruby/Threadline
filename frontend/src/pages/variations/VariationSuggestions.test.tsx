import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { NextStep, PaymentDetail, PaymentStep, SuggestionCard as Card } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { VARIATION, variationStep } from "../../test/variations";
import { Step } from "../event/EventNext";
import { PaymentNext } from "../payments/PaymentNext";
import { SuggestionCard } from "../today/SuggestionCard";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());
const Where = () => <p>At {useLocation().pathname}</p>;
const card = (overrides: Partial<Card>): Card => ({
  id: "s1", type: "variation_answered", title: "Is this the Engineer's answer?", action: "Check and record it", small: false, reason: "It arrived after your price.", new_evidence: "",
  event: { id: "f1", title: "Rooftop plant move", variation_id: "v1" }, issue_id: null, clause: null, changes: [], edits: [], edited: false, due_date: null, can_remind: true, remind_at: null, dismiss_reasons: [],
  sources: [{ item_id: "i1", title: "EI-038, our assessment", date: "2026-12-24", quote: "We assess this change at AED 205,000", link: "/variations/v1?item=i1" }],
  form: { on: "2026-12-24", amount: "205000.00", days: 0, answer: "less", quote: "We assess this change at AED 205,000", lines: [] }, ...overrides,
});
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("the Engineer's answer opens filled in from the email, and nothing's saved until you check it", async () => {
  const api = stubApi({ [`GET ${P}/variations/v1/`]: VARIATION, [`POST ${P}/suggestions/s1/accept/`]: {} });
  renderInProject(<SuggestionCard card={card({})} />);
  expect(screen.getByRole("link", { name: "Rooftop plant move" })).toHaveAttribute("href", "/variations/v1");
  await press("Check and record it");
  expect(await screen.findByLabelText("What did they say?")).toHaveValue("less");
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

test("an event that reads like a change can become a variation, or stay an event", async () => {
  const api = stubApi({ [`POST ${P}/events/e1/track-as-variation/`]: { variation_id: "v1" }, [`POST ${P}/events/e1/move-to-payment/`]: {} });
  const step = { ...variationStep("due"), kind: "is_variation", title: "Is this a change to the work?" } as unknown as NextStep;
  renderInProject(<ToastProvider><Routes><Route path="/" element={<Step step={step} home="events/e1" />} /><Route path="*" element={<Where />} /></Routes></ToastProvider>);
  await press("No, it's an event");
  await press("Yes, follow it as a variation");
  expect(await screen.findByText("At /variations/v1")).toBeInTheDocument();
  expect(api.sent(`POST ${P}/events/e1/move-to-payment/`)).toEqual([{ stays_event: true }]);
});

test("a statement can include what was agreed, and take it back out", async () => {
  const api = stubApi({ [`POST ${P}/variations/v1/payment/`]: VARIATION });
  const step = { ...variationStep("due"), kind: "variation", title: "Include the AED 205,000 agreed for “Rooftop plant move”?", payment: { id: "o1", title: "", month: "December" } } as unknown as PaymentStep;
  renderInProject(<ToastProvider><PaymentNext payment={{ id: "o1", next: [step], closed_on: null, dates: {} } as unknown as PaymentDetail} /></ToastProvider>);
  expect(screen.getByRole("link", { name: "Open the variation" })).toHaveAttribute("href", "/variations/v1");
  await press("It's in this statement");
  await press("Undo");
  expect(api.sent(`POST ${P}/variations/v1/payment/`)).toEqual([{ payment_id: "o1", included: true }, { payment_id: "o1", included: false }]);
});
