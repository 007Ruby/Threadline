import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { dayLabel, dueWords } from "../../data/dates";
import { renderInProject } from "../../test/project";
import { AI_WHY } from "../../test/sources";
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

test("Why? always has somewhere to go, even with no clause and no record", () => {
  const bare = { ...AI_WHY, clause: null, record: null, accepted_by: null, reason: "" };
  const links = () => screen.getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")]);
  const first = renderInProject(<WhyDue why={{ ...bare, origin: "manual", entered_by: "Ruby" }} />);
  expect(screen.getByText(/^Ruby added this date by hand/)).toHaveTextContent("It isn't linked to a clause.");
  expect(links()).toEqual([["Open the contract", "/contract"], ["Open Late drawings", "/events/e1"]]);
  first.unmount();
  const second = renderInProject(<WhyDue why={{ ...bare, origin: "contract", entered_by: "Ruby" }} />);
  expect(links()).toEqual([["Open Contract dates", "/settings?tab=contract-dates"], ["Open Late drawings", "/events/e1"]]);
  expect(screen.queryByText("Your contract")).not.toBeInTheDocument();
  second.unmount();
  renderInProject(<WhyDue why={{ ...bare, origin: "target", target_by: "Ruby" }} />);
  expect(screen.getByText(/^Ruby set this target/)).toHaveTextContent("The contract gives no number of days.");
});

test("a period typed over a clause offers the clause to compare", () => {
  renderInProject(<WhyDue why={{ ...AI_WHY, origin: "contract", accepted_by: null, entered_by: "Ruby", days: 14 }} />);
  expect(screen.getByText(/^Ruby entered it by hand/)).toHaveTextContent("Compare it with the clause: “not later than 28 days” Open Part I, 20.1 Contractor's Claims");
});

test("a step in someone else's hands says whose", () => {
  renderInProject(<><NextItem title="Waiting for the IPC" holder="engineer" /><NextItem title="Send the tax invoice" /></>);
  expect(within(screen.getByRole("article", { name: "Waiting for the IPC" })).getByText("With the Engineer")).toBeInTheDocument();
  expect(within(screen.getByRole("article", { name: "Send the tax invoice" })).queryByText(/^With the/)).not.toBeInTheDocument();
});
