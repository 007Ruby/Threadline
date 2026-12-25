import { expect, test } from "vitest";
import { layThread, lengthAtDepth } from "./threadPath";
import type { Box, Stops } from "./threadPath";

const box = (x: number, y: number, w: number, h: number): Box => ({ x, y, w, h });
const WIDE: Stops = {
  pageWidth: 1280,
  keep: box(100, 270, 560, 166), icons: box(720, 130, 510, 400), heading: box(100, 760, 1080, 42),
  words: [box(190, 880, 330, 115), box(820, 880, 220, 115), box(160, 1175, 390, 115), box(760, 1175, 350, 115)],
  form: box(440, 1610, 400, 600),
};
const PHONE: Stops = {
  pageWidth: 375,
  keep: box(20, 180, 335, 128), icons: box(20, 480, 335, 250), heading: box(20, 960, 335, 28),
  words: [box(40, 1060, 115, 38), box(240, 1060, 75, 38), box(30, 1218, 135, 38), box(217, 1218, 121, 38)],
  form: box(20, 1530, 335, 600),
};

/** Points along the thread, worked out from its curves. */
function points(path: string): [number, number][] {
  const numbers = (path.match(/-?\d+(\.\d+)?/g) ?? []).map(Number);
  const found: [number, number][] = [];
  for (let i = 2; i + 5 < numbers.length; i += 6) {
    const [x0, y0, x1, y1, x2, y2, x3, y3] = numbers.slice(i - 2, i + 6) as [number, number, number, number, number, number, number, number];
    for (let step = 0; step <= 20; step += 1) {
      const t = step / 20;
      const u = 1 - t;
      const mix = (a: number, b: number, c: number, d: number) => u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d;
      found.push([mix(x0, x1, x2, x3), mix(y0, y1, y2, y3)]);
    }
  }
  return found;
}

test.each([["a laptop", WIDE], ["a phone", PHONE]])("on %s it's one unbroken line that ends just above the form", (_, stops) => {
  const { path } = layThread(stops);
  expect(path.match(/M/g)).toHaveLength(1);
  expect(points(path).at(-1)?.[0]).toBeCloseTo(stops.form.x + stops.form.w / 2, 0);
  expect(points(path).at(-1)?.[1]).toBeCloseTo(stops.form.y - 24, 0);
});

test.each([["a laptop", WIDE], ["a phone", PHONE]])("on %s it never crosses the four words", (_, stops) => {
  const crossing = points(layThread(stops).path).filter(([x, y]) =>
    stops.words.some((word) => x > word.x && x < word.x + word.w && y > word.y && y < word.y + word.h));
  expect(crossing).toEqual([]);
});

test("each part continues the one before it", () => {
  const { path, toIcons, toKeep } = layThread(WIDE);
  expect(toIcons.startsWith(toKeep)).toBe(true);
  expect(path.startsWith(toIcons)).toBe(true);
});

test("scrolling further shows more, and the end shows all of it", () => {
  const depths = [0, 100, 100, 250, 400];
  expect(lengthAtDepth(depths, 1000, 50)).toBe(250);
  expect(lengthAtDepth(depths, 1000, 200)).toBe(750);
  expect(lengthAtDepth(depths, 1000, 9999)).toBe(1000);
});
