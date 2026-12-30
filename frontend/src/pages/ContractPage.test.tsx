import { act, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ContractPage, reflow } from "./ContractPage";

const P = "/api/projects/p1";
const TEXT = {
  parts: [
    { id: "a", name: "Contract Agreement", precedence_rank: 1, chunks: [{ id: "k1", heading: "1 Agreement", clause_refs: ["1"], text: "The parties agree." }] },
    {
      id: "b", name: "Part I — General Conditions", precedence_rank: 2,
      chunks: [{ id: "k2", heading: "20.1 Contractor's Claims", clause_refs: ["20.1"], text: "Notice shall be given\nnot later than 28 days after awareness." }],
    },
  ],
};

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("shows every part and clause with a contents list", async () => {
  stubApi({ [`GET ${P}/contract/text/`]: TEXT });
  renderInProject(<ContractPage />, "/contract");
  expect(await screen.findByRole("heading", { name: "20.1 Contractor's Claims" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Part I — General Conditions" })).toHaveAttribute("href", "#part-b");
  expect(screen.getByText("The parties agree.")).toBeInTheDocument();
});

test("a link highlights the quoted words for two seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  stubApi({ [`GET ${P}/contract/text/`]: TEXT });
  renderInProject(<ContractPage />, "/contract?chunk=k2&quote=not%20later%20than%2028%20days");
  const marked = await screen.findByText("not later than 28 days");
  expect(marked.tagName).toBe("MARK");
  expect(document.getElementById("clause-k2")).toHaveClass("clause-flash");
  await act(async () => vi.advanceTimersByTime(2100));
  expect(screen.queryByText("not later than 28 days", { selector: "mark" })).toBeNull();
  expect(document.getElementById("clause-k2")).not.toHaveClass("clause-flash");
});

test("a quote that isn't found still highlights the clause", async () => {
  stubApi({ [`GET ${P}/contract/text/`]: TEXT });
  renderInProject(<ContractPage />, "/contract?chunk=k2&quote=42%20days");
  await screen.findByRole("heading", { name: "20.1 Contractor's Claims" });
  expect(document.getElementById("clause-k2")).toHaveClass("clause-flash");
  expect(document.querySelector("mark")).toBeNull();
});

test("lines broken mid-sentence are joined, and paragraphs kept", () => {
  expect(reflow("shall give\nnotice.\n\nNext paragraph")).toBe("shall give notice.\n\nNext paragraph");
});

test("a project without a contract says so", async () => {
  stubApi({ [`GET ${P}/contract/text/`]: { parts: [] } });
  renderInProject(<ContractPage />, "/contract");
  expect(await screen.findByText("No contract has been added to this project yet. A project manager can upload it.")).toBeInTheDocument();
});
