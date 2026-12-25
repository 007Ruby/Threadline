import { useProject } from "../../app/ProjectContext";

const figures = (value: number) => Number(value).toLocaleString("en-GB", { maximumFractionDigits: 2 });

/** Amounts in the project's currency: "AED 3,920,000". */
export function useMoney() {
  const project = useProject();
  return (value: number) => `${project.currency ?? "AED"} ${figures(value)}`;
}

/** In a table that names the currency once: "3,920,000", or "Not yet". */
export const figure = (value: number | null) => (value === null ? "Not yet" : figures(value));
