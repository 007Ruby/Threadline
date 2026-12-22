import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ChatMessage } from "../api/types";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ChatbotPage } from "./ChatbotPage";

const P = "/api/projects/p1";
const ANSWER: ChatMessage = {
  id: "m2", role: "assistant", created_at: "", content: "Notice is due within 28 days [C1]. See [E1] and [I1].",
  citations: [
    { key: "C1", kind: "clause", label: "Part I, 20.1 Contractor's Claims", excerpt: "not later than 28 days", event_id: null, item_id: null },
    { key: "E1", kind: "event", label: "Late drawings", excerpt: "", event_id: "e1", item_id: null },
    { key: "I1", kind: "item", label: "RFI-023", excerpt: "", event_id: "e1", item_id: "i1" },
  ],
};
const QUESTION: ChatMessage = { id: "m1", role: "user", content: "Notice period?", created_at: "", citations: [] };
const thread = (messages: ChatMessage[]) => ({ id: "t1", title: "Notice period", messages });
const BASE = {
  [`GET ${P}/chats/`]: [{ id: "t1", title: "Notice period", updated_at: "" }],
  [`GET ${P}/events/`]: [{ id: "e1", title: "Late drawings" }, { id: "e2", title: "IPC 5" }],
  [`GET ${P}/chats/t1/`]: thread([QUESTION, ANSWER]),
};

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

test("a new chat offers starter questions and says attaching an event is optional", async () => {
  stubApi(BASE);
  renderInProject(<ChatbotPage />);
  expect(screen.getByText("What can I help with?")).toBeInTheDocument();
  expect(screen.getByText(/Attaching an event is optional and makes the answer more precise/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Skill (optional)")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "How do I turn on email forwarding?" }));
  expect(screen.getByLabelText("Your question")).toHaveValue("How do I turn on email forwarding?");
});

test("sending posts the question and shows the saved conversation", async () => {
  const api = stubApi({ ...BASE, [`POST ${P}/chats/`]: { thread_id: "t1", message: ANSWER } });
  renderInProject(<ChatbotPage />);
  await userEvent.type(screen.getByLabelText("Your question"), "Notice period?");
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(api.sent(`POST ${P}/chats/`)).toEqual([{ message: "Notice period?", thread_id: null, event_ids: [] }]);
  expect(await screen.findByText(/Notice is due within 28 days/)).toBeInTheDocument();
});

test("Enter sends and Shift+Enter adds a line", async () => {
  const api = stubApi({ ...BASE, [`POST ${P}/chats/`]: { thread_id: "t1", message: ANSWER } });
  renderInProject(<ChatbotPage />);
  const box = screen.getByLabelText("Your question");
  await userEvent.type(box, "First line{Shift>}{Enter}{/Shift}second line");
  expect(api.sent(`POST ${P}/chats/`)).toEqual([]);
  await userEvent.type(box, "{Enter}");
  expect(api.sent(`POST ${P}/chats/`)[0]).toMatchObject({ message: "First line\nsecond line" });
});

test("citations become links, and contract citations open their text", async () => {
  stubApi(BASE);
  renderInProject(<ChatbotPage />);
  await userEvent.click(await screen.findByRole("button", { name: "Notice period" }));
  expect(await screen.findByRole("link", { name: "[E1]" })).toHaveAttribute("href", "/events/e1");
  expect(screen.getByRole("link", { name: "[I1]" })).toHaveAttribute("href", "/events/e1?item=i1");
  await userEvent.click(screen.getByRole("button", { name: "[C1]" }));
  expect(screen.getByText("not later than 28 days")).toBeInTheDocument();
});

test("a failure shows the server's explanation and keeps the question", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "POST") return new Response(JSON.stringify({ detail: "Add OPENAI_API_KEY to backend/.env to use the chatbot." }), { status: 503 });
      const found = (BASE as Record<string, unknown>)[`GET ${path}`];
      return found === undefined ? new Response(null, { status: 404 }) : new Response(JSON.stringify(found));
    }),
  );
  renderInProject(<ChatbotPage />);
  await userEvent.type(screen.getByLabelText("Your question"), "Hello");
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("OPENAI_API_KEY");
  expect(screen.getByLabelText("Your question")).toHaveValue("Hello");
});
