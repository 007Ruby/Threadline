import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { HelpTip } from "./HelpTip";

const show = () => render(<><HelpTip label="What's an IPC?">The amount certified. <a href="/clause">See the clause</a></HelpTip><button type="button">Elsewhere</button></>);

test("it opens on hover and closes on leaving", async () => {
  show();
  const mark = screen.getByRole("button", { name: "What's an IPC?" });
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
  await userEvent.hover(mark);
  expect(screen.getByRole("note")).toHaveTextContent("The amount certified.");
  await userEvent.unhover(mark);
  await waitFor(() => expect(screen.queryByRole("note")).not.toBeInTheDocument());
});

test("the keyboard opens it, reaches the link inside, and Escape closes it", async () => {
  show();
  await userEvent.tab();
  expect(screen.getByRole("note")).toBeInTheDocument();
  await userEvent.tab();
  expect(screen.getByRole("link", { name: "See the clause" })).toHaveFocus();
  expect(screen.getByRole("note")).toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
});

test("a tap opens it, and tapping elsewhere closes it", async () => {
  show();
  await userEvent.pointer({ keys: "[TouchA]", target: screen.getByRole("button", { name: "What's an IPC?" }) });
  expect(screen.getByRole("note")).toBeInTheDocument();
  await userEvent.pointer({ keys: "[TouchA]", target: screen.getByRole("button", { name: "Elsewhere" }) });
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
});
