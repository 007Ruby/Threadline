import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { bestPlace } from "./helpPlace";

const CLOSE_AFTER = 150; // Long enough to move from the question mark onto the words.

/**
 * A small question mark that says what the word beside it means. It opens on hover, keyboard focus or a tap, and closes
 * on leaving it, tapping elsewhere or Escape. It opens wherever it covers the fewest buttons; on a phone it opens in
 * the page itself, so it never covers any.
 */
export function HelpTip({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLSpanElement>(null);
  const pop = useRef<HTMLSpanElement>(null);
  const closing = useRef<ReturnType<typeof setTimeout>>(undefined);
  const stay = () => clearTimeout(closing.current);
  const leave = () => { stay(); closing.current = setTimeout(() => setOpen(false), CLOSE_AFTER); };
  useEffect(() => () => clearTimeout(closing.current), []);

  // Safari doesn't focus a button when it's clicked, so losing focus isn't enough to close it.
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  useLayoutEffect(() => {
    if (!open || !pop.current || !wrap.current || getComputedStyle(pop.current).position === "static") return;
    const mark = wrap.current.getBoundingClientRect();
    const { width, height } = pop.current.getBoundingClientRect();
    const others = [...document.querySelectorAll("button, a, input, select, textarea")]
      .filter((element) => !wrap.current!.contains(element)).map((element) => element.getBoundingClientRect());
    const place = bestPlace(mark, { width, height }, others, { width: document.documentElement.clientWidth, height: window.innerHeight });
    pop.current.style.left = `${place.x - mark.left}px`;
    pop.current.style.top = `${place.y - mark.top}px`;
  }, [open]);

  return (
    <>
    {/* The space keeps the button's name apart from the word beside it when a screen reader reads the line. */}
    {" "}<span
      ref={wrap}
      className="help"
      onMouseEnter={() => { stay(); setOpen(true); }}
      onMouseLeave={leave}
      onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}
    >
      <button type="button" className="tip-button" aria-label={label} aria-expanded={open} onFocus={() => setOpen(true)} onClick={() => setOpen(true)}>?</button>
      {open && <span ref={pop} className="help-pop" role="note">{children}</span>}
    </span>
    </>
  );
}
