import { useEffect, useRef } from "react";
import type { RefObject } from "react";
import { lengthAtDepth, layThread, NARROW } from "./threadPath";
import type { Box } from "./threadPath";

const SAMPLES = 600;

/**
 * The thread that travels down the landing page. It measures the elements marked data-thread, lays the path through
 * them, and draws as much as has been scrolled to. The opening draws by itself, because that's the headline.
 */
export function ScrollThread({ page }: { page: RefObject<HTMLDivElement | null> }) {
  const svg = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const root = page.current;
    const drawing = svg.current;
    if (!root || !drawing || typeof ResizeObserver === "undefined") return;
    const stillness = window.matchMedia("(prefers-reduced-motion: reduce)");
    const path = drawing.querySelector<SVGPathElement>(".thread-line")!;
    const cross = drawing.querySelector<SVGPathElement>(".thread-cross")!;
    const dots = [...drawing.querySelectorAll("circle")];
    let shown = 0;
    let goal = 0;
    let keepLength = 0;
    let openingLength = 0;
    let total = 0;
    let depths: number[] = [];
    let frame = 0;
    let previous = 0;

    const draw = () => {
      path.style.strokeDasharray = `${shown} ${total + 20}`;
      path.style.visibility = shown > 0 ? "visible" : "hidden";
      const written = shown >= keepLength ? "visible" : "hidden";
      for (const mark of [cross, ...dots]) mark.style.visibility = written;
    };

    const step = (now: number) => {
      const elapsed = Math.min(64, now - previous);
      previous = now;
      // Ease towards the goal, with a top speed so the opening reads as writing.
      const limit = (goal <= openingLength ? 2 : 7) * elapsed;
      const move = (goal - shown) * (1 - Math.exp(-elapsed / 170));
      shown += Math.max(-limit, Math.min(limit, move));
      const arrived = Math.abs(goal - shown) < 0.5;
      if (arrived) shown = goal;
      draw();
      frame = arrived ? 0 : requestAnimationFrame(step);
    };

    const follow = () => {
      if (depths.length === 0) return;
      const { top, bottom } = root.getBoundingClientRect();
      const atEnd = bottom - window.innerHeight < 8;
      goal = atEnd ? total : Math.max(openingLength, lengthAtDepth(depths, total, window.innerHeight * 0.72 - top));
      if (stillness.matches) {
        shown = goal = total;
        draw();
      } else if (!frame) {
        previous = performance.now();
        frame = requestAnimationFrame(step);
      }
    };

    const lay = () => {
      const origin = root.getBoundingClientRect();
      const boxes = (name: string): Box[] =>
        [...root.querySelectorAll(`[data-thread="${name}"]`)].map((element) => {
          const { left, top, width, height } = element.getBoundingClientRect();
          return { x: left - origin.left, y: top - origin.top, w: width, h: height };
        });
      const [keep, icons, heading, form] = ["keep", "icons", "heading", "form"].map((name) => boxes(name)[0]);
      const [emails, rfis, notices, claims] = boxes("word");
      if (!keep || !icons || !heading || !form || !emails || !rfis || !notices || !claims) return;
      const shape = layThread({ pageWidth: root.offsetWidth, keep, icons, heading, words: [emails, rfis, notices, claims], form });
      const measure = (d: string) => {
        path.setAttribute("d", d);
        return path.getTotalLength();
      };
      keepLength = measure(shape.toKeep);
      openingLength = measure(shape.toIcons);
      total = measure(shape.path);
      cross.setAttribute("d", shape.cross);
      dots.forEach((dot, index) => {
        const [x, y] = shape.dots[index] ?? [0, 0];
        dot.setAttribute("cx", String(x));
        dot.setAttribute("cy", String(y));
      });
      drawing.style.strokeWidth = root.offsetWidth <= NARROW ? "4" : "4.5";
      let deepest = 0;
      depths = Array.from({ length: SAMPLES + 1 }, (_, index) => {
        deepest = Math.max(deepest, path.getPointAtLength((total * index) / SAMPLES).y);
        return deepest;
      });
      draw();
      follow();
    };

    // Runs once straight away, then whenever the page changes size, such as when an error message appears.
    const observer = new ResizeObserver(lay);
    observer.observe(root);
    // The heading font can change the words' widths without changing the page's height.
    void document.fonts?.ready.then(() => root.isConnected && lay());
    window.addEventListener("scroll", follow, { passive: true });
    stillness.addEventListener("change", follow);
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", follow);
      stillness.removeEventListener("change", follow);
      cancelAnimationFrame(frame);
    };
  }, [page]);
  return (
    <svg ref={svg} className="tl-thread" aria-hidden="true">
      <path className="thread-line" />
      <path className="thread-cross" />
      <circle r="5" />
      <circle r="5" />
    </svg>
  );
}
