import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { SuggestionCard as Card } from "../../api/types";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { SuggestionCard } from "../today/SuggestionCard";
import { IpcForm } from "./PaymentForms";

const P = "/api/projects/p1";
afterEach(() => vi.unstubAllGlobals());

const card = (overrides: Partial<Card> = {}): Card => ({
  id: "s1", type: "ipc_received", title: "Is this the IPC for October?", action: "Check and record it", small: false,
  reason: "Its subject says No. 7, the same as the statement for October.", new_evidence: "", event: null, issue_id: null,
  payment: { id: "o1", month: "October 2026", asked: 4850000 },
  sources: [{ item_id: "i1", title: "Interim Payment Certificate No. 7", date: "2026-12-10", quote: "", link: "/payments?payment=o1&item=i1" }],
  form: { on: "2026-12-10", amount: "3920000.00", quote: "IPC 7 is certified at AED 3,920,000.", lines: [{ kind: "refused", amount: "930000.00", quote: "" }] },
  clause: null, changes: [], edits: [], edited: false, due_date: null, can_remind: true, remind_at: null, dismiss_reasons: [], ...overrides,
});

test("an IPC suggestion opens the form filled in, beside the words it came from", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: {} });
  renderInProject(<SuggestionCard here card={card()} />);
  expect(screen.getByRole("link", { name: "Interim Payment Certificate No. 7" })).toHaveAttribute("href", "/payments?payment=o1&item=i1");
  expect(screen.getByText("IPC 7 is certified at AED 3,920,000.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Change|Edit/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Check and record it" }));
  expect(screen.getByLabelText("IPC dated")).toHaveValue("2026-12-10");
  expect(screen.getByLabelText("Amount certified")).toHaveValue(3920000);
  expect(screen.getByRole("status")).toHaveTextContent("This adds up to the AED 4,850,000 you asked for.");
  await userEvent.selectOptions(screen.getByLabelText("Why it was left out"), "Retention");
  await userEvent.click(screen.getByRole("button", { name: "Save the IPC" }));
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ form: { on: "2026-12-10", amount: "3920000", lines: [{ kind: "retention", amount: "930000" }] } }]);
});

test("an amount the email doesn't say is asked for, never guessed", async () => {
  stubApi({});
  renderInProject(<SuggestionCard here card={card({ form: { on: "2026-12-10", amount: null, quote: "", lines: [] } })} />);
  await userEvent.click(screen.getByRole("button", { name: "Check and record it" }));
  expect(screen.getByText("The email doesn't clearly say how much was certified, so enter it yourself.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save the IPC" })).toBeDisabled();
});

test("a remittance and a statement open their own forms", async () => {
  const api = stubApi({ [`POST ${P}/suggestions/s1/accept/`]: {} });
  renderInProject(<SuggestionCard here card={card({ type: "payment_received", form: { on: "2026-12-16", amount: "1000000.00", quote: "", lines: [] } })} />);
  await userEvent.click(screen.getByRole("button", { name: "Check and record it" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(`POST ${P}/suggestions/s1/accept/`)).toEqual([{ form: { on: "2026-12-16", amount: "1000000", lines: [] } }]);
});

test("the form says what isn't explained, and when the figures go over", async () => {
  renderInProject(<IpcForm asked={1000000} onSave={() => undefined} />);
  await userEvent.type(screen.getByLabelText("Amount certified"), "900000");
  expect(screen.getByRole("status")).toHaveTextContent("AED 100,000 of the AED 1,000,000 you asked for isn't explained yet.");
  await userEvent.type(screen.getByLabelText("Amount certified"), "0");
  expect(screen.getByRole("status")).toHaveTextContent("This is AED 8,000,000 more than you asked for. Check the figures.");
});

test("an amount left out shows its own sentence from the email", async () => {
  const lines = [{ kind: "retention", amount: "290000.00", quote: "Certified at AED 1, after AED 290,000 retention." }, { kind: "refused", amount: "140000.00", quote: "AED 140,000 of blockwork is not certified." }];
  renderInProject(<IpcForm asked={1000000} start={{ on: "2026-12-10", amount: "570000.00", quote: "Certified at AED 1, after AED 290,000 retention.", lines }} onSave={() => undefined} />);
  expect(screen.getByText("AED 140,000 of blockwork is not certified.")).toBeInTheDocument();
  expect(screen.queryByText("Certified at AED 1, after AED 290,000 retention.")).not.toBeInTheDocument(); // Already beside the email.
});
