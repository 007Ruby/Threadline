import { KEEP_CROSS, KEEP_CURVES, KEEP_DOTS, KEEP_START } from "./strokes";

/** Where something sits on the page, in pixels from the page's top left. */
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** The places the thread passes, in order. */
export interface Stops {
  pageWidth: number;
  keep: Box;
  icons: Box;
  /** The "Draft" heading. */
  heading: Box;
  /** Emails, RFIs, Notices, Claims. */
  words: [Box, Box, Box, Box];
  form: Box;
}

export interface ThreadShape {
  /** The whole thread, and the parts of it that end after "Keep it" and after the icons. */
  path: string;
  toKeep: string;
  toIcons: string;
  cross: string;
  dots: [number, number][];
}

/** Below this width the page is one column, so the thread takes tighter turns. */
export const NARROW = 860;

const fixed = (value: number) => value.toFixed(1);

/** Lays one unbroken thread: "Keep it", through the icons, around the four words and down to the sign-up form. */
export function layThread({ pageWidth, keep, icons, heading, words, form }: Stops): ThreadShape {
  const narrow = pageWidth <= NARROW;
  let path = "";
  let last: { x: number; y: number; dx: number; dy: number } | null = null;

  /** Curve on to a point, arriving in the direction (dx, dy). */
  const to = (x: number, y: number, dx: number, dy: number) => {
    const size = Math.hypot(dx, dy) || 1;
    const next = { x, y, dx: dx / size, dy: dy / size };
    if (!last) path = `M${fixed(x)} ${fixed(y)}`;
    else {
      const pull = Math.hypot(x - last.x, y - last.y) * 0.42;
      path += `C${fixed(last.x + last.dx * pull)} ${fixed(last.y + last.dy * pull)} ${fixed(x - next.dx * pull)} ${fixed(y - next.dy * pull)} ${fixed(x)} ${fixed(y)}`;
    }
    last = next;
  };
  const loop = (x: number, y: number, r: number) => {
    to(x, y + r, 1, 0);
    to(x + r, y, 0, -1);
    to(x, y - r, -1, 0);
    to(x - r, y, 0, 1);
    to(x, y + r, 1, 0.1);
  };

  // "Keep it", written in from the left edge of the page.
  const scale = keep.h / 158;
  const penX = (value: number) => keep.x + (8 + value) * scale;
  const penY = (value: number) => keep.y + (112 + value) * scale;
  to(-12, keep.y + keep.h * 0.4, 1, -0.1);
  to(penX(KEEP_START[0]), penY(KEEP_START[1]), 20, -34);
  for (const [ax, ay, bx, by, x, y] of KEEP_CURVES) {
    path += `C${fixed(penX(ax))} ${fixed(penY(ay))} ${fixed(penX(bx))} ${fixed(penY(by))} ${fixed(penX(x))} ${fixed(penY(y))}`;
    last = { x: penX(x), y: penY(y), dx: 0.743, dy: -0.669 };
  }
  const toKeep = path;

  // Through the icons. On a phone they sit below the text, so the thread first runs down the right edge.
  if (narrow) {
    to(pageWidth - 9, keep.y + keep.h + 60, 0, 1);
    to(pageWidth - 9, icons.y - 40, 0, 1);
    to(icons.x + icons.w * 0.5, icons.y - 6, -1, 0.05);
    to(icons.x - 6, icons.y + icons.h * 0.3, 0, 1);
  }
  const atIcon = (across: number, down: number, dx: number, dy: number) => to(icons.x + icons.w * across, icons.y + icons.h * down, dx, dy);
  atIcon(0.14, 0.56, 1, -0.3);
  loop(icons.x + icons.w * 0.27, icons.y + icons.h * 0.3, narrow ? 15 : 26);
  atIcon(0.4, 0.17, 1, -0.2);
  atIcon(0.56, 0.36, -0.1, 1);
  atIcon(0.47, 0.68, -0.3, 1);
  atIcon(0.56, 0.86, 1, -0.3);
  atIcon(0.73, 0.3, 0.3, -1);
  atIcon(0.88, 0.3, 0.5, 1);
  atIcon(0.86, 0.8, -0.1, 1);
  const toIcons = path;

  // Under the first word of each row, up through the gap, and over the second. It never crosses a letter.
  const [emails, rfis, notices, claims] = words;
  const middle = (box: Box) => box.y + box.h / 2;
  const centre = (box: Box) => box.x + box.w / 2;
  const margin = narrow ? 13 : 46;
  const clear = narrow ? 14 : 24;
  const left = Math.max(9, Math.min(emails.x, notices.x) - margin);
  const right = Math.min(pageWidth - 9, Math.max(rfis.x + rfis.w, claims.x + claims.w) + margin);
  const row = (first: Box, second: Box) => {
    to(left, middle(first), 0, 1);
    to(centre(first), first.y + first.h + clear, 1, 0);
    to((first.x + first.w + second.x) / 2, middle(first), 0.15, -1);
    to(centre(second), second.y - clear, 1, 0);
    to(right, middle(second) + 8, 0, 1);
  };
  to(pageWidth / 2, heading.y - (narrow ? 34 : 46), -1, 0.04);
  to(left, heading.y + heading.h / 2, 0, 1);
  row(emails, rfis);
  to(pageWidth / 2, (emails.y + emails.h + notices.y) / 2 + clear / 2, -1, 0.05);
  row(notices, claims);
  to(centre(form), form.y - 24, 0, 1);

  const [x1, y1, x2, y2] = KEEP_CROSS;
  return {
    path, toKeep, toIcons,
    cross: `M${fixed(penX(x1))} ${fixed(penY(y1))}L${fixed(penX(x2))} ${fixed(penY(y2))}`,
    dots: KEEP_DOTS.map(([x, y]) => [penX(x), penY(y)]),
  };
}

/**
 * How much of the thread to show once the page is read down to a given depth. `depths` holds the lowest point reached
 * at evenly spaced lengths, so parts of the thread that climb back up are drawn along with what's beside them.
 */
export function lengthAtDepth(depths: number[], total: number, depth: number): number {
  const index = depths.findIndex((value) => value >= depth);
  return index < 0 ? total : (total * index) / (depths.length - 1);
}
