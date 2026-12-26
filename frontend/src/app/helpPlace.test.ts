import { expect, test } from "vitest";
import { bestPlace, type Box } from "./helpPlace";

const box = (left: number, top: number, width: number, height: number): Box => ({ left, top, right: left + width, bottom: top + height });
const PAGE = { width: 1200, height: 800 };
const WORDS = { width: 300, height: 100 };
const mark = box(300, 200, 20, 20);

test("it opens below when nothing is there", () => {
  expect(bestPlace(mark, WORDS, [], PAGE)).toEqual({ x: 288, y: 228 });
});

test("it moves beside the mark rather than cover the buttons below", () => {
  const buttons = [box(280, 260, 120, 40), box(410, 260, 80, 40)];
  const { x, y } = bestPlace(mark, WORDS, buttons, PAGE);
  expect(x).toBeGreaterThan(mark.right);
  expect(buttons.some((b) => b.left < x + 300 && b.right > x && b.top < y + 100 && b.bottom > y)).toBe(false);
});

test("it stays on the page at the right edge", () => {
  const { x } = bestPlace(box(1160, 200, 20, 20), WORDS, [], PAGE);
  expect(x + 300).toBeLessThanOrEqual(1200);
});
