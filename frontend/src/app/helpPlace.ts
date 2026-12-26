/** Where a question mark's words open. Buttons and links stay clear, so reading a definition never hides what to do next. */
export interface Box { left: number; top: number; right: number; bottom: number }
export interface Size { width: number; height: number }
export interface Point { x: number; y: number }

const GAP = 8;
const EDGE = 12;

function covers({ x, y }: Point, { width, height }: Size, other: Box) {
  return other.right > other.left && other.left < x + width && other.right > x && other.top < y + height && other.bottom > y;
}

/** The first spot, of a few around the mark, that covers the fewest of the page's buttons and links. */
export function bestPlace(mark: Box, size: Size, others: Box[], page: Size): Point {
  const middle = (mark.top + mark.bottom) / 2 - size.height / 2;
  const beside = mark.right + GAP;
  const farRight = page.width - EDGE - size.width;
  const inside = (x: number) => Math.max(EDGE, Math.min(x, farRight));
  const spots: Point[] = [
    { x: inside(mark.left - EDGE), y: mark.bottom + GAP },
    ...[beside, (beside + farRight) / 2, farRight].filter((x) => x >= beside && x <= farRight)
      .flatMap((x) => [middle, mark.bottom - size.height, mark.top].map((y) => ({ x, y }))),
    { x: inside(mark.left - EDGE), y: mark.top - GAP - size.height },
  ];
  const cost = (spot: Point) => others.filter((other) => covers(spot, size, other)).length + (spot.y < GAP || spot.y + size.height > page.height ? 1.5 : 0);
  return spots.reduce((best, spot) => (cost(spot) < cost(best) ? spot : best));
}
