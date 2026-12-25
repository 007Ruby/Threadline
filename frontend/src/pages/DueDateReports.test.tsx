import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { EventDetailPage } from "./EventDetailPage";
import { AI_SOURCE } from "../test/sources";
import { WhyButton } from "./sources/WhyButton";

const P = "/api/projects/p1";
const deadline = (id: string, origin: "ai" | "manual") => ({
  id, kind: "deadline", date: "2026-12-01", title: `Due ${id}`, body: "", responds_to_id: null, status: "open", origin,
});

afterEach(() => vi.unstubAllGlobals());

function renderEvent(timeline: object[], routes: Record<string, unknown> = {}, suggestions: object[] = []) {
  const api = stubApi({
    [`GET ${P}/events/e1/`]: { id: "e1", title: "Drawings", description: "", occurred_on: null, status: "open", timeline, suggested_due_dates: suggestions },
    ...routes,
  });
  renderInProject(<Routes><Route path="/events/:eventId" element={<EventDetailPage />} /></Routes>, "/events/e1?item=d1");
  return api;
}

test("an AI due date that doesn't apply is also reported, escalated when ticked", async () => {
  const api = renderEvent([deadline("d1", "ai")], { [`PATCH ${P}/deadlines/d1/`]: {}, [`POST ${P}/reports/`]: {} });
  await userEvent.type(await screen.findByLabelText("Reason it doesn't apply"), "Notice was waived");
  await userEvent.type(screen.getByLabelText("Anything else for the team? (optional)"), "Wrong clause");
  await userEvent.click(screen.getByRole("checkbox", { name: /Escalate/ }));
  await userEvent.click(screen.getByRole("button", { name: "Not applicable" }));
  expect(api.sent(`PATCH ${P}/deadlines/d1/`)).toEqual([{ status: "not_applicable", status_reason: "Notice was waived" }]);
  expect(api.sent(`POST ${P}/reports/`)).toEqual([
    { kind: "due_date_not_applicable", target_id: "d1", comment: "Wrong clause", escalate: true },
  ]);
});

test("a manual due date that doesn't apply can be escalated too", async () => {
  const api = renderEvent([deadline("d1", "manual")], { [`PATCH ${P}/deadlines/d1/`]: {}, [`POST ${P}/reports/`]: {} });
  await userEvent.type(await screen.findByLabelText("Reason it doesn't apply"), "Withdrawn");
  await userEvent.click(screen.getByRole("checkbox", { name: /Escalate/ }));
  await userEvent.click(screen.getByRole("button", { name: "Not applicable" }));
  expect(api.sent(`POST ${P}/reports/`)).toEqual([{ kind: "due_date_not_applicable", target_id: "d1", comment: "", escalate: true }]);
});
test("an AI source can be reported as wrong from its Why? popup", async () => {
  const api = stubApi({ [`GET ${P}/deadlines/d1/source/`]: AI_SOURCE, [`POST ${P}/reports/`]: {} });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  await userEvent.click(await screen.findByRole("button", { name: "This source is wrong" }));
  await userEvent.type(screen.getByLabelText("Comments (optional)"), "This is 20.2, not 20.1");
  await userEvent.click(screen.getByRole("button", { name: "Send report" }));
  expect(api.sent(`POST ${P}/reports/`)).toEqual([
    { kind: "wrong_source", target_id: "d1", comment: "This is 20.2, not 20.1", escalate: false },
  ]);
});

test("a person's own due date has no This source is wrong button", async () => {
  stubApi({ [`GET ${P}/deadlines/d1/source/`]: { ...AI_SOURCE, origin: "manual" } });
  renderInProject(<WhyButton deadlineId="d1" />);
  await userEvent.click(screen.getByRole("button", { name: "Why is this due?" }));
  await screen.findByText("Entered by ruby.");
  expect(screen.queryByRole("button", { name: "This source is wrong" })).toBeNull();
});
