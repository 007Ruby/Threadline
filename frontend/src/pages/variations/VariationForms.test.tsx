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
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(310000);
  await userEvent.selectOptions(screen.getByLabelText("What did they say?"), "less");
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(null);
  await userEvent.type(screen.getByLabelText("Amount (optional)"), "205000");
  await save();
  expect(onSave).toHaveBeenCalledWith({ answer: "less", on: "2026-12-24", amount: "205000", days: "" });
});

test("figures already typed or read are kept when the answer changes", async () => {
  render(<AnswerForm asked={ASKED} start={{ answer: "less", amount: "205000", days: 0 }} onSave={vi.fn()} />);
  await userEvent.selectOptions(screen.getByLabelText("What did they say?"), "agreed");
  expect(screen.getByLabelText("Amount (optional)")).toHaveValue(205000);
});

test("adding one needs only a name, and says when nothing's in writing", async () => {
  const onSave = vi.fn();
  render(<DetailsForm adding onSave={onSave} />);
  expect(screen.getByRole("button", { name: "Add this variation" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("What's changing"), " Door hardware ");
  await userEvent.click(screen.getByRole("checkbox"));
  await save("Add this variation");
  expect(onSave).toHaveBeenCalledWith({ title: "Door hardware", reference: "", description: "", instructed_on: null, in_writing: false });
});
