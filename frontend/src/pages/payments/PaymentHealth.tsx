import { useState } from "react";
import { Link } from "react-router-dom";
import type { PaymentRow, Payments } from "../../api/types";
import { monthYear } from "../../data/dates";
import { type Bar, averageWords, barName, monthWords, panel, scaleFor } from "./health";

const SHOWN = 12;

/** One row of bars, a month each. Hovering, focusing or tapping a month explains it below. */
function Bars({ title, who, what, rows, scale, pick, picked, onPick }: {
  title: string; who: string; what: "certification" | "payment"; rows: PaymentRow[]; scale: number; pick: string; picked: string; onPick: (id: string) => void;
}) {
  const steps = rows.map((row) => row.health![what]);
  const { height, line, bars } = panel(steps, scale);
  const deadline = steps.some((step) => step.due);
  return (
    <div className="health-panel">
      <h3>{title} <span className="quiet">{who}{!deadline && ". Your contract gives no deadline, so bars show how many days each took."}</span></h3>
      <div className="health-bars" style={{ gridTemplateColumns: `repeat(${rows.length}, minmax(4.5rem, 1fr))` }}>
        <span className="health-line" style={{ top: line }} aria-hidden="true" />
        {rows.map((row, index) => {
          const bar = bars[index]!;
          return (
            <button key={row.id} type="button" className="health-month" style={{ height }} aria-label={barName(title, row, bar)} aria-pressed={picked === row.id}
              aria-controls={pick} onMouseEnter={() => onPick(row.id)} onFocus={() => onPick(row.id)} onClick={() => onPick(row.id)}>
              {bar.height > 0 && <span className={`health-bar is-${bar.look}`} style={{ top: bar.top, height: bar.height }} />}
              <span className="health-label" style={{ top: bar.labelTop }}>{bar.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

const KEY: [Bar["look"], string, string][] = [["late", "is-late", "Days late"], ["waiting", "is-waiting", "Late and still waiting"], ["early", "is-early", "Days early"]];

/**
 * Payment health, folded away above What's next: the averages, then each month against its deadline. The table below
 * holds the exact dates, so it isn't repeated here.
 */
export function PaymentHealth({ payments, health }: { payments: PaymentRow[]; health: Payments["health"] }) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState("");
  const started = payments.filter((row) => row.health && row.health.certification.state !== "not_started").sort((a, b) => a.month.localeCompare(b.month));
  if (!health || started.length === 0) return null;
  const rows = started.slice(-SHOWN);
  const now = rows.find((row) => row.id === picked) ?? rows[rows.length - 1]!;
  const steps = rows.flatMap((row) => [row.health!.certification, row.health!.payment]);
  const scale = scaleFor(steps);
  const looks = new Set(panel(steps, scale).bars.map((bar) => bar.look));
  const props = { rows, scale, pick: "health-month", picked: now.id, onPick: setPicked };
  return (
    <section className="health" aria-label="Payment health">
      <h2>
        <button type="button" className="health-toggle" aria-expanded={open} aria-controls="health-body" onClick={() => setOpen(!open)}>
          Payment health
          <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20"><path d="M5 8l5 5 5-5" /></svg>
        </button>
      </h2>
      {open && (
        <div id="health-body" className="health-body">
          <div className="health-averages">
            <p>{averageWords("Payments", health.payment)}</p>
            <p>{averageWords("Certifications", health.certification)}</p>
          </div>
          <div className="table-scroll">
            <div className="health-chart">
              <Bars title="Certification" who="by the Engineer" what="certification" {...props} />
              <Bars title="Payment" who="by the Employer" what="payment" {...props} />
              <div className="health-months" style={{ gridTemplateColumns: `repeat(${rows.length}, minmax(4.5rem, 1fr))` }} aria-hidden="true">
                {rows.map((row) => <span key={row.id}>{monthYear(row.month)}</span>)}
              </div>
            </div>
          </div>
          <ul className="health-key">
            <li><span className="key-line" />The deadline</li>
            {KEY.filter(([look]) => looks.has(look)).map(([look, style, words]) => <li key={look}><span className={`key-mark ${style}`} />{words}</li>)}
          </ul>
          <p id="health-month" className="health-now" aria-live="polite">
            <strong>{monthYear(now.month)}.</strong> {monthWords(now)} <Link to={`/payments?payment=${now.id}`}>Open {monthYear(now.month)}</Link>
          </p>
          {started.length > SHOWN && <p className="small quiet">The graph shows the last {SHOWN} months. The averages count all {started.length}.</p>}
        </div>
      )}
    </section>
  );
}
