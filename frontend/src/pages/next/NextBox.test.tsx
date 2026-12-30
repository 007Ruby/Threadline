import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { dayLabel, dueWords } from "../../data/dates";
import { renderInProject } from "../../test/project";
import { AI_WHY } from "../../test/sources";
import { NextBox, NextItem, option, WhyDue } from "./NextBox";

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

const item = (onSelect = vi.fn(), toggle = vi.fn()) => {
  render(
    <NextItem title="AED 840,000, 213 days late" text="The Employer had until 31 May to pay." why={{ open: false, toggle }}
      actions={<button type="button">Record money received</button>}
      more={[...option(true, "Start a claim", "For when the delay cost you time or money.", onSelect), ...option(false, "Not needed", "Takes this off.", vi.fn())]} />,
  );
  return { onSelect, toggle };
};

test("the rest wait under More, each saying what it does", async () => {
  const { onSelect } = item();
  expect(screen.queryByRole("button", { name: "Start a claim" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "More" }));
  const claim = screen.getByRole("button", { name: "Start a claim" });
  expect(claim).toHaveAccessibleDescription("For when the delay cost you time or money.");
  expect(screen.queryByRole("button", { name: "Not needed" })).not.toBeInTheDocument();
  await userEvent.click(claim);
  expect(onSelect).toHaveBeenCalledOnce();
  // It closes behind you, so what the option opens isn't pushed down.
  expect(screen.queryByRole("button", { name: "Start a claim" })).not.toBeInTheDocument();
});

test("Why? stands apart from the buttons that do something", async () => {
  const { toggle } = item();
  const why = screen.getByRole("button", { name: "Why?" });
  expect(why.closest(".next-actions")).toBeNull();
  await userEvent.click(why);
  expect(toggle).toHaveBeenCalledOnce();
});

test("with nothing else to offer, there's no More", () => {
  render(<NextItem title="Send your notice" text="By 3 June." actions={<button type="button">Write the notice</button>} />);
  expect(screen.queryByRole("button", { name: "More" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Why?" })).not.toBeInTheDocument();
});
