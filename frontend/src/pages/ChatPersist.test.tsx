import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { renderInProject } from "../test/project";
import { stubApi } from "../test/stubApi";
import { ChatbotPage } from "./ChatbotPage";

const P = "/api/projects/p1";
const THREAD = {
  id: "t1", title: "Notice period",
  messages: [{ id: "m1", role: "assistant", content: "Earlier answer", created_at: "", citations: [] }],
};
const BASE = {
  [`GET ${P}/chats/`]: [{ id: "t1", title: "Notice period", updated_at: "" }],
  [`GET ${P}/chat/skills/`]: [],
  [`GET ${P}/events/`]: [],
  [`GET ${P}/chats/t1/`]: THREAD,
};

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

test("coming back to the Chatbot reopens the last chat", async () => {
  localStorage.setItem("chat-thread-p1", "t1");
  stubApi(BASE);
  renderInProject(<ChatbotPage />, "/chatbot");
  expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
});

test("a chat in the page address opens directly", async () => {
  stubApi(BASE);
  renderInProject(<ChatbotPage />, "/chatbot?thread=t1");
  expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
});

test("opening a chat remembers it, and New chat forgets it", async () => {
  stubApi(BASE);
  renderInProject(<ChatbotPage />, "/chatbot");
  await userEvent.click(await screen.findByRole("button", { name: "Notice period" }));
  expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
  expect(localStorage.getItem("chat-thread-p1")).toBe("t1");
  await userEvent.click(screen.getByRole("button", { name: "+ New chat" }));
  expect(screen.getByText("What can I help with?")).toBeInTheDocument();
  expect(localStorage.getItem("chat-thread-p1")).toBeNull();
});

test("a remembered chat that no longer exists falls back to a new chat", async () => {
  localStorage.setItem("chat-thread-p1", "gone");
  stubApi(BASE);
  renderInProject(<ChatbotPage />, "/chatbot");
  await waitFor(() => expect(localStorage.getItem("chat-thread-p1")).toBeNull());
  expect(screen.getByText("What can I help with?")).toBeInTheDocument();
});

test("sending in a new chat remembers the chat it creates", async () => {
  stubApi({ ...BASE, [`POST ${P}/chats/`]: { thread_id: "t1", message: THREAD.messages[0] } });
  renderInProject(<ChatbotPage />, "/chatbot");
  await userEvent.type(screen.getByLabelText("Your question"), "Hello{Enter}");
  await waitFor(() => expect(localStorage.getItem("chat-thread-p1")).toBe("t1"));
});
