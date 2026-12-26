import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { projectPath, useProjectMutation, useVariations } from "../../api/queries";
import type { VariationRow } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { dayLabel, daysUntil, dueWords } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Term } from "../glossary/Term";
import { termForRow } from "../glossary/terms";
import { NextBox, NextItem } from "../next/NextBox";
import { DetailsForm, type VariationWords } from "./VariationForms";

function AddVariation() {
  const project = useProject();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const add = useProjectMutation(project.id, (words: VariationWords) => sendJson<VariationRow>(projectPath(project.id, "variations/"), "POST", words));
  return (
    <>
      <div className="section-head">
        <h2>Every variation</h2>
        <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close" : "Add"}</button>
      </div>
      {open && (
        <div className="add-panel">
          <DetailsForm adding pending={add.isPending} error={add.error} onSave={(words) => add.mutate(words, { onSuccess: ({ id }) => navigate(`/variations/${id}`) })} />
        </div>
      )}
    </>
  );
}

function Row({ row }: { row: VariationRow }) {
  return (
    <tr>
      <th scope="row"><Link to={`/variations/${row.id}`}>{row.title}</Link>{row.reference && <span className="small quiet"> {row.reference}</span>}</th>
      <td className={row.instructed_on ? undefined : "quiet"}>{row.instructed_on ? dayLabel(row.instructed_on) : "No date recorded"}</td>
      <td className={row.closed_on ? "quiet" : undefined}>
        {row.status}
        {row.payment && <span className="small quiet"> In <Link to={`/payments?payment=${row.payment.id}`}>{row.payment.month}'s statement</Link></span>}
        {row.event && <span className="small quiet"> See <Link to={`/events/${row.event.id}`}>{row.event.title}</Link></span>}
      </td>
    </tr>
  );
}

/** Variations: every change to the work, what the most urgent ones need, and where each has got to. */
export function VariationsPage() {
  const project = useProject();
  const list = useVariations(project.id);
  if (list.isPending) return <Loading />;
  if (list.isError) return <Failed error={list.error} />;
  const { variations, next } = list.data;
  return (
    <div className="page record-page">
      <header className="record-header">
        <h1>Variations</h1>
        <p className="purpose">One for each change to the work<Term name="variation" />: what was instructed, what you asked for, and whether the Engineer has agreed.</p>
      </header>
      <NextBox empty="Nothing needed right now. Variations that need you will show here.">
        {next.map((step) => {
          const term = termForRow({ ...step, card_type: step.card?.type });
          return (
            <NextItem
              key={step.variation.id} title={step.due_date ? `${step.short}, ${dueWords(step.due_date)}` : step.short} text={step.text} holder={step.holder}
              help={term && <Term name={term} />} late={Boolean(step.due_date && daysUntil(step.due_date) < 0)}
              actions={<Link className="btn" to={`/variations/${step.variation.id}`} aria-label={`Open ${step.variation.title}`}>Open the variation</Link>}
            />
          );
        })}
      </NextBox>
      <section className="happened" aria-label="Every variation">
        <AddVariation />
        {variations.length === 0 && <p className="draft-note">None yet. When an email tells you to change the work, Threadline suggests adding one. You can add one yourself too.</p>}
        {variations.length > 0 && (
          <div className="table-scroll">
            <table className="money-table variations-table">
              <thead><tr><th scope="col">Variation</th><th scope="col">Instructed</th><th scope="col">Where it's at</th></tr></thead>
              <tbody>{variations.map((row) => <Row key={row.id} row={row} />)}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
