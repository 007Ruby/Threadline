import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

type Scope = Pick<typeof screen, "findByRole" | "getByRole">;

/** Open More on an item. Give the item when the page has several. */
export const openMore = async (scope: Scope = screen) => userEvent.click(await scope.findByRole("button", { name: "More" }));

/** Choose something kept under More. */
export async function chooseMore(name: string, scope: Scope = screen) {
  await openMore(scope);
  await userEvent.click(scope.getByRole("button", { name }));
}
