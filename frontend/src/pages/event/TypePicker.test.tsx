import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { EventDetail } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { stubApi } from "../../test/stubApi";
import { TypePicker } from "./TypePicker";

const PATCH = "PATCH /api/projects/p1/events/e1/";
afterEach(() => vi.unstubAllGlobals());
const show = (type: EventDetail["type"], name = "") => {
  const api = stubApi({ [PATCH]: {} });
  renderInProject(<ToastProvider><TypePicker event={{ id: "e1", type, type_name: name } as EventDetail} /></ToastProvider>);
  return api;
};

test("changing the type says nothing moved, and can be undone", async () => {
  const api = show("information_delay");
  await userEvent.selectOptions(screen.getByLabelText("Type"), "Variation");
  expect(await screen.findByText("Now Variation. Every record is still here.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(api.sent(PATCH)).toEqual([{ type: "variation" }, { type: "information_delay", type_name: "" }]);
});

test("Other needs a name before it's saved", async () => {
  const api = show("variation");
  await userEvent.selectOptions(screen.getByLabelText("Type"), "Other");
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await userEvent.type(screen.getByLabelText("What would you call it?"), "Storm damage");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(api.sent(PATCH)).toEqual([{ type: "other", type_name: "Storm damage" }]);
});

test("an event nobody has given a type asks for one", () => {
  show("");
  expect(screen.getByLabelText("Type")).toHaveDisplayValue("Choose what caused it");
});
