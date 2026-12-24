import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderInProject } from "../../test/project";
import { DownloadClaim } from "./DownloadClaim";

test("the download says what its appendices are", () => {
  renderInProject(<DownloadClaim publicationId="pub1" kind="claim" />);
  expect(screen.getByText(/The emails it cites and any files you picked are its appendices/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Word file" })).toBeInTheDocument();
});
