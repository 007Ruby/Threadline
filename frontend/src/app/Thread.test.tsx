import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ThreadLine, ThreadSteps } from "./Thread";

const STEPS = [
  { key: "sent", label: "Statement sent", note: "14 Nov 2026", done: true },
  { key: "certified", label: "Certified", note: "Waiting", done: false },
  { key: "paid", label: "Paid", note: "", done: false },
];

test("the thread runs through the steps that are done", () => {
  render(<ThreadSteps label="Progress" steps={STEPS} />);
  const steps = within(screen.getByRole("list", { name: "Progress" })).getAllByRole("listitem");
  expect(steps.map((step) => Boolean(step.querySelector(".thread-stroke")))).toEqual([true, false, false]);
  expect(steps[0]).toHaveTextContent("Done.");
});

test("the next step is marked as the current one", () => {
  render(<ThreadSteps label="Progress" steps={STEPS} />);
  expect(screen.getAllByRole("listitem").map((step) => step.getAttribute("aria-current"))).toEqual([null, "step", null]);
});

test("the line beside a list is hidden from screen readers", () => {
  const { container } = render(<ThreadLine />);
  expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
});
