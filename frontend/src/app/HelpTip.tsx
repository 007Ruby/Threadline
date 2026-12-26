import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

const EDGE = 12;

/**
 * A small question mark that explains the words beside it. It opens on hover, keyboard focus or a tap, and closes on
 * leaving it, tapping elsewhere or Escape. What's inside is only made when it opens, so a page can have many.
 */
export function HelpTip({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLSpanElement>(null);
  const pop = useRef<HTMLSpanElement>(null);

  // Safari doesn't focus a button when it's clicked, so losing focus isn't enough to close it.
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  // Near the right edge of the page, move it left so none of it is cut off.
  useLayoutEffect(() => {
    if (!open || !pop.current) return;
    pop.current.style.transform = "";
    const over = pop.current.getBoundingClientRect().right - (document.documentElement.clientWidth - EDGE);
    if (over > 0) pop.current.style.transform = `translateX(${-over}px)`;
  }, [open]);

  return (
    <>
    {/* The space keeps the button's name apart from the word beside it when a screen reader reads the line. */}
    {" "}<span
      ref={wrap}
      className="help"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onKeyDown={(event) => { if (event.key === "Escape") setOpen(false); }}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}
    >
      <button type="button" className="tip-button" aria-label={label} aria-expanded={open} onFocus={() => setOpen(true)} onClick={() => setOpen(true)}>?</button>
      {open && <span ref={pop} className="help-pop" role="note">{children}</span>}
    </span>
    </>
  );
}
