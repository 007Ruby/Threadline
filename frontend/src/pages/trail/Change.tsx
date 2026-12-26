import { useState, type ReactNode } from "react";

/** What a row on the trail recorded, with one button that opens the form to correct it. */
export function Change({ name, figures, form }: { name: string; figures?: ReactNode; form: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="stack">
      {figures}
      <div><button type="button" className="btn" aria-expanded={open} aria-label={`Change ${name}`} onClick={() => setOpen(!open)}>{open ? "Close" : "Change"}</button></div>
      {open && form(() => setOpen(false))}
    </div>
  );
}
