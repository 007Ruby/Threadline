import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const css = readFileSync("src/styles.css", "utf8");
const token = (name: string) => css.match(new RegExp(`--${name}: (#[0-9a-f]{6})`))![1]!;

/** WCAG contrast between two hex colours. */
function contrast(a: string, b: string) {
  const light = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((at) => {
      const value = parseInt(hex.slice(at, at + 2), 16) / 255;
      return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    }) as [number, number, number];
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [high, low] = [light(a), light(b)].sort((x, y) => y - x) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

test("the app uses the landing page's colours", () => {
  expect([token("paper"), token("line-tint"), token("sky"), token("line"), token("ink"), token("thread")]).toEqual(
    ["#f4f9fe", "#e3effb", "#c5ddf5", "#1d4f91", "#0b1f3f", "#e8560a"],
  );
  expect(css).toContain("--font: Overpass");
});

test("text stays readable on every surface it sits on", () => {
  for (const text of ["ink", "ink-soft", "line", "due"]) {
    for (const surface of ["sheet", "paper", "line-tint"]) {
      expect(contrast(token(text), token(surface)), `${text} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
  }
});

test("orange draws the thread, never text or backgrounds", () => {
  const uses = css.split("\n").filter((line) => line.includes("var(--thread)"));
  expect(uses.every((line) => /stroke: var\(--thread\)/.test(line))).toBe(true);
});
