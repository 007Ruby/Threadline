import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { Item } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { InboxPage } from "./InboxPage";

const P = "/api/projects/p1";
const email = { direction: "received" as const, from: "Layla <l@engineer.example>", to: ["us@buildco.example"], cc: [], attachments: ["EI-047.pdf"] };
const item = (extra: Partial<Item>): Item => ({
  id: "a", type: "email", title: "EI-047", body: "See attached.", occurred_on: "2026-12-10", added_at: "", event_id: null, event_title: null,
  tab: "action", email, suggestion: null, ...extra,
});

function setup(items: Item[]) {
  stubApi({ [`GET ${P}/items/`]: items, [`GET ${P}/events/`]: [], [`GET ${P}/brief/`]: { new_today: 0, decisions_needed: 1, due_soon: 0 } });
  renderInProject(<InboxPage />, "/?item=a");
}

afterEach(() => vi.unstubAllGlobals());

test("an attachment downloads as it arrived, and its text opens in place", async () => {
  setup([item({ files: [{ id: "f1", filename: "EI-047.pdf", size: 48_200, text_source: "text", text: "Replace the tiles with Omani marble.", truncated: false }] })]);
  const link = await screen.findByRole("link", { name: /EI-047.pdf 48 KB/ });
  expect(link).toHaveAttribute("href", `${P}/items/a/attachments/f1/`);
  expect(link).toHaveAttribute("download", "EI-047.pdf");
  await userEvent.click(screen.getByRole("button", { name: "Read" }));
  const text = screen.getByRole("region", { name: "Text of EI-047.pdf" });
  expect(within(text).getByText("Replace the tiles with Omani marble.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Hide text" }));
  expect(screen.queryByRole("region", { name: "Text of EI-047.pdf" })).not.toBeInTheDocument();
});

test("text read from a scan carries a warning, and unreadable files say so", async () => {
  setup([item({ files: [
    { id: "f1", filename: "invoice.pdf", size: 2_400_000, text_source: "ocr", text: "AED 50,400", truncated: true },
    { id: "f2", filename: "model.dwg", size: 900_000, text_source: "unsupported", text: "", truncated: false },
  ] })]);
  await userEvent.click(await screen.findByRole("button", { name: "Read" }));
  expect(screen.getByText(/Read from a scan by the AI/)).toBeInTheDocument();
  expect(screen.getByText(/AED 50,400/)).toHaveTextContent("…");
  expect(screen.getByText("model.dwg: This type of file isn't read.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /invoice.pdf 2.4 MB/ })).toBeInTheDocument();
});

test("older emails still list their attachment names", async () => {
  setup([item({ files: [] })]);
  expect(await screen.findByText("EI-047.pdf")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /EI-047.pdf/ })).not.toBeInTheDocument();
});
