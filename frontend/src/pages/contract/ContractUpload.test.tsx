import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ContractCheck } from "../../api/types";
import { ToastProvider } from "../../app/Toast";
import { renderInProject } from "../../test/project";
import { reply, stubApi } from "../../test/stubApi";
import { ContractPage } from "../ContractPage";

const C = "/api/projects/p1/contract";
const CHECK: ContractCheck = {
  id: "v2", file: "Reem Gardens.pdf", uploaded_by: "Ruby", replaces: false, pages: 30, clauses: 185, words: 12850, warnings: ["Page 7 had almost no text."],
  parts: [{ name: "General Conditions", sections: 163, first: ["1.1 Definitions", "1.2 Interpretation"] }],
};
const show = (summary: object, extra: Record<string, unknown> = {}) => {
  const api = stubApi({ [`GET ${C}/text/`]: { parts: [] }, [`GET ${C}/`]: { parts: [], documents: [], can_manage: true, ...summary }, ...extra });
  renderInProject(<ToastProvider><ContractPage /></ToastProvider>, "/contract");
  return api;
};
const choose = async () => {
  await screen.findByRole("button", { name: "Upload the contract" });
  await userEvent.upload(screen.getByLabelText("Contract file"), new File(["%PDF"], "Reem Gardens.pdf", { type: "application/pdf" }));
};
afterEach(() => vi.unstubAllGlobals());

test("a manager uploads the file from the Contract page", async () => {
  const api = show({}, { [`POST ${C}/upload/`]: CHECK });
  await choose();
  await waitFor(() => expect(api.sent(`POST ${C}/upload/`)).toHaveLength(1));
  expect((api.sent(`POST ${C}/upload/`)[0] as FormData).get("file")).toHaveProperty("name", "Reem Gardens.pdf");
});

test("a file that can't be read says why", async () => {
  show({}, { [`POST ${C}/upload/`]: reply(400, { file: "This PDF has almost no readable text." }) });
  await choose();
  expect(await screen.findByText(/almost no readable text/)).toBeInTheDocument();
});

test("what was read is shown, with anything that looks wrong, before it's used", async () => {
  const api = show({ to_check: CHECK }, { [`POST ${C}/uploads/v2/use/`]: undefined });
  expect(await screen.findByRole("heading", { name: "Check what was read from Reem Gardens.pdf" })).toBeInTheDocument();
  expect(screen.getByText(/30 pages, 185 numbered clauses, 12,850 words/)).toBeInTheDocument();
  expect(screen.getByText("Page 7 had almost no text.")).toBeInTheDocument();
  expect(screen.getByText("1.2 Interpretation")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Upload the contract" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Use this contract" }));
  expect(api.sent(`POST ${C}/uploads/v2/use/`)).toHaveLength(1);
});

test("someone who isn't a manager can't upload", async () => {
  show({ can_manage: false });
  expect(await screen.findByText(/A project manager can upload it/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Upload/ })).not.toBeInTheDocument();
});
