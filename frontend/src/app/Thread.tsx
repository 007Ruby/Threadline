import type { ReactNode } from "react";

/**
 * The orange thread from the landing page. In the app it ties things together: records on an event, and the steps of
 * a payment. It's decoration, so screen readers skip it.
 */

/** One row's length of thread, down the side of a list. Rows join up, whatever their height. */
export function ThreadLine() {
  return (
    <svg className="thread-line" aria-hidden="true" viewBox="0 0 28 100" preserveAspectRatio="none">
      <path className="thread-stroke" d="M14 0C6 25 6 35 14 50C22 65 22 75 14 100" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export interface ThreadStep {
  key: string;
  label: string;
  note: string;
  done: boolean;
  // A question mark beside the label, for a word that needs explaining.
  help?: ReactNode;
}

/** Steps that always happen in the same order. The thread runs through the ones already done. */
export function ThreadSteps({ label, steps }: { label: string; steps: ThreadStep[] }) {
  const next = steps.find((step) => !step.done)?.key;
  return (
    <ol className="thread-steps" aria-label={label}>
      {steps.map((step) => (
        <li key={step.key} className={step.done ? "is-done" : undefined} aria-current={step.key === next ? "step" : undefined}>
          <svg aria-hidden="true" viewBox="0 0 100 28" preserveAspectRatio="none">
            <path className={step.done ? "thread-stroke" : "thread-waiting"} d="M0 14C25 6 35 6 50 14C65 22 75 22 100 14" vectorEffect="non-scaling-stroke" />
          </svg>
          <strong>{step.label}{step.help}</strong>
          <span className="small quiet">{step.note}</span>
          <span className="sr-only">{step.done ? " Done." : " Not done."}</span>
        </li>
      ))}
    </ol>
  );
}
