import { useState, type ReactNode } from "react";

export interface AddChoice {
  key: string;
  label: string;
  form: (close: () => void) => ReactNode;
}

/** One Add button for everything a person can add. Pick what it is, then only that form opens. */
export function AddPanel({ choices }: { choices: AddChoice[] }) {
  const [open, setOpen] = useState(false);
  const [chosen, setChosen] = useState("");
  const close = () => {
    setOpen(false);
    setChosen("");
  };
  return (
    <>
      <div className="section-head">
        <h2>What's happened</h2>
        <button type="button" className="btn" aria-expanded={open} onClick={() => (open ? close() : setOpen(true))}>{open ? "Close" : "Add"}</button>
      </div>
      {open && (
        <div className="add-panel">
          <div className="next-actions" role="group" aria-label="What do you want to add?">
            {choices.map((choice) => (
              <button key={choice.key} type="button" className="btn btn-quiet" aria-pressed={chosen === choice.key} onClick={() => setChosen(choice.key)}>{choice.label}</button>
            ))}
          </div>
          {choices.find((choice) => choice.key === chosen)?.form(close)}
        </div>
      )}
    </>
  );
}
