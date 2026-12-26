import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { dayLabel, dueWords } from "../../data/dates";
import { renderInProject } from "../../test/project";
import { NextBox, NextItem, WhyDue } from "./NextBox";

const NOW = new Date(2026, 11, 26, 9);

test("dates read the way people say them", () => {
  expect(dayLabel("2026-12-08", NOW)).toBe("8 December");
  expect(dayLabel("2027-01-15", NOW)).toBe("15 January 2027"); // The year only when it isn't this one.
  expect([dueWords("2027-01-15", NOW), dueWords("2026-12-26", NOW), dueWords("2026-12-27", NOW), dueWords("2026-12-23", NOW)])
    .toEqual(["due in 20 days", "due today", "due tomorrow", "3 days late"]);
});

test("an empty box says so in its own words", () => {
  renderInProject(<NextBox empty="Every payment is up to date.">{[]}</NextBox>);
  expect(screen.getByRole("region", { name: "What's next" })).toHaveTextContent("Every payment is up to date.");
});

test("a date entered by hand doesn't pretend to have a clause or a count", () => {
  renderInProject(<WhyDue why={{ clause: null, record: null, start: null, start_label: "", days: null, basis: "calendar", due: null, origin: "manual" }} />);
  expect(screen.getByText("No clause was recorded for this date.")).toBeInTheDocument();
  expect(screen.getByText("It was entered by hand.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "This source is wrong" })).not.toBeInTheDocument();
});

test("a step in someone else's hands says whose", () => {
  renderInProject(<><NextItem title="Waiting for the IPC" holder="engineer" /><NextItem title="Send the tax invoice" /></>);
  expect(within(screen.getByRole("article", { name: "Waiting for the IPC" })).getByText("With the Engineer")).toBeInTheDocument();
  expect(within(screen.getByRole("article", { name: "Send the tax invoice" })).queryByText(/^With the/)).not.toBeInTheDocument();
});
