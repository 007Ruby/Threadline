import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { changeFigures } from "./figures";
import { AnswerForm, DetailsForm, PriceForm } from "./VariationForms";

const ASKED = { amount: "310000.00", days: 9 };
const save = (name = "Save") => userEvent.click(screen.getByRole("button", { name }));

test("figures read the way people say them, and say when there's no extra time", () => {
  const money = (value: number) => `AED ${value}`;
  expect([changeFigures(money, 5, 1), changeFigures(money, 5, 0), changeFigures(money, null, 3), changeFigures(money, null, null)])
    .toEqual(["AED 5 and 1 day", "AED 5 and no extra time", "3 days", ""]);
});

test("a price can be money, time or both", async () => {
  const onSave = vi.fn();
  render(<PriceForm start={{ on: "2026-11-12", amount: null, days: null, unclear: true }} onSave={onSave} />);
  expect(screen.getByText(/doesn't clearly say how much/)).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Extra days (optional)"), "9");
  await save();
  expect(onSave).toHaveBeenCalledWith({ on: "2026-11-12", amount: "", days: "9" });
});

test("agreeing starts from what you asked for, and less starts empty", async () => {
  const onSave = vi.fn();
  render(<AnswerForm asked={ASKED} start={{ on: "2026-12-24" }} onSave={onSave} />);
  for (const choice of screen.getAllByRole("radio")) expect(choice).not.toBeChecked(); // Nothing is assumed.
  await userEvent.click(screen.getByRole("radio", { name: /^Agreed, with/ }));
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(310000);
  await userEvent.click(screen.getByRole("radio", { name: /^Agreed for less/ }));
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(null);
  await userEvent.type(screen.getByLabelText("Amount (optional)"), "205000");
  await save();
  expect(onSave).toHaveBeenCalledWith({ answer: "less", on: "2026-12-24", amount: "205000", days: "" });
});

test("figures already typed or read are kept when the answer changes", async () => {
  render(<AnswerForm asked={ASKED} start={{ answer: "less", amount: "205000", days: 0 }} onSave={vi.fn()} />);
  await userEvent.click(screen.getByRole("radio", { name: /^Agreed, with/ }));
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(205000);
});

test("the details need only a name, and say when nothing's in writing", async () => {
  const onSave = vi.fn();
  render(<DetailsForm onSave={onSave} />);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("What's changing"), " Door hardware ");
  await userEvent.click(screen.getByRole("checkbox"));
  await save();
  expect(onSave).toHaveBeenCalledWith({ title: "Door hardware", reference: "", description: "", instructed_on: null, in_writing: false });
});

test("every answer says what follows, and one with no figures sends none", async () => {
  const onSave = vi.fn();
  render(<AnswerForm asked={ASKED} start={{ on: "2026-12-24" }} onSave={onSave} />);
  expect(screen.getAllByRole("radio")).toHaveLength(8);
  await userEvent.click(screen.getByRole("radio", { name: /^Agreed, with/ }));
  await userEvent.click(screen.getByRole("radio", { name: /^Not a variation.*claim it, keep talking, or accept/ }));
  expect(screen.queryByLabelText("Amount (optional)")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(onSave).toHaveBeenCalledWith({ answer: "not_variation", on: "2026-12-24", amount: "", days: "" });
});

test("something else needs their words", async () => {
  const onSave = vi.fn();
  render(<AnswerForm asked={ASKED} start={{ on: "2026-12-24", answer: "" }} onSave={onSave} />);
  expect(screen.getByText(/doesn't clearly match one of these/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("radio", { name: /^Something else/ }));
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.type(screen.getByRole("textbox", { name: "What did they say?" }), "Get three quotes first.");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ answer: "other", note: "Get three quotes first." }));
});

test("before a price has gone out, there are three replies and three other ways it can go", async () => {
  const onSave = vi.fn();
  render(<AnswerForm asked={{}} priced={false} start={{ on: "2026-12-24" }} onSave={onSave} />);
  expect(screen.getAllByRole("radio").map((choice) => choice.closest("label")!.querySelector("strong")!.textContent)).toEqual([
    "Not a variation", "It's a variation, but don't do it", "Yes, send a proposal", "They sent a variation order", "Still discussing price or time", "Something else",
  ]);
  await userEvent.click(screen.getByRole("radio", { name: /^Yes, send a proposal.*Starting before a variation order arrives/ }));
  await save();
  expect(onSave).toHaveBeenCalledWith({ answer: "proposal", on: "2026-12-24", amount: "", days: "" });
});

test("an order has a number, and starts from what you asked for", async () => {
  const onSave = vi.fn();
  render(<AnswerForm asked={ASKED} start={{ on: "2026-12-24" }} onSave={onSave} />);
  await userEvent.click(screen.getByRole("radio", { name: /^They sent a variation order/ }));
  await userEvent.type(screen.getByLabelText("Order number"), "VO-07");
  await save();
  expect(onSave).toHaveBeenCalledWith({ answer: "order", on: "2026-12-24", amount: "310000", days: "9", number: "VO-07" });
});

test("an order that comes before any price can leave it empty", async () => {
  render(<AnswerForm asked={{}} priced={false} start={{ answer: "order" }} onSave={vi.fn()} />);
  expect(screen.getByText(/leave the amount and days empty/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
});
