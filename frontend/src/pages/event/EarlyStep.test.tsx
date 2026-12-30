import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { EventDetail, NextStep } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { chooseMore } from "../../test/more";
import { stubApi } from "../../test/stubApi";
import { variationStep } from "../../test/variations";
import { EventNext } from "./EventNext";

const E = "/api/projects/p1/events/e1";
afterEach(() => vi.unstubAllGlobals());
const show = async (steps: NextStep[], event: Partial<EventDetail> = {}) => {
  const api = stubApi({ [`GET ${E}/next/`]: { items: steps, settled: [] }, [`PATCH ${E}/`]: {}, [`POST ${E}/sent/`]: {}, [`POST ${E}/drafts/`]: { id: "d1" } });
  renderInProject(
    <ToastProvider>
      <Routes>
        <Route path="/drafts/:id" element={<p>The draft</p>} />
        <Route path="*" element={<EventNext event={{ id: "e1", type: "access_delay", status: "open", ...event } as EventDetail} onClose={() => undefined} />} />
      </Routes>
    </ToastProvider>,
  );
  if (steps[0]) await screen.findByRole("heading", { name: steps[0].title });
  return api;
};
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

test("the first step is written, or recorded as already sent", async () => {
  const api = await show([variationStep("first", { title: "Tell the Engineer you can't get in", document: "rfi" })]);
  await press("I've sent it");
  await userEvent.type(screen.getByLabelText("Title"), "North gate");
  await press("Mark as sent");
  expect(api.sent(`POST ${E}/sent/`)[0]).toMatchObject({ kind: "rfi", title: "North gate" });
  await press("Write the RFI");
  expect(await screen.findByText("The draft")).toBeInTheDocument();
  expect(api.sent(`POST ${E}/drafts/`)).toEqual([{ kind: "rfi" }]);
});

test("the day you became aware is changed where the notice counts from it", async () => {
  const api = await show([variationStep("protect", { document: "notice", aware_on: "2026-12-03" })]);
  await chooseMore("Change when you became aware");
  expect(screen.getByLabelText("Became aware on")).toHaveValue("2026-12-03");
  await userEvent.clear(screen.getByLabelText("Became aware on"));
  await userEvent.type(screen.getByLabelText("Became aware on"), "2026-12-01");
  await press("Save");
  expect(api.sent(`PATCH ${E}/`)).toEqual([{ aware_on: "2026-12-01" }]);
});

test("either can be turned down, then asked again", async () => {
  const api = await show([variationStep("first", { title: "Tell the Engineer you can't get in", document: "rfi" })], { notice_not_needed: true });
  await chooseMore("Not needed");
  await press("Undo");
  await press("Ask me again");
  expect(api.sent(`PATCH ${E}/`)).toEqual([{ first_step_not_needed: true }, { first_step_not_needed: false }, { notice_not_needed: false }]);
});
