import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useContractChanges, useProjectMutation } from "../../api/queries";
import type { ContractAmendment, ContractChange, ContractChanges as Changes } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel, formatDate } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { useMoney } from "../payments/money";
import { clauseLink } from "../sources/links";
import { changeFigures } from "../variations/figures";
import { UploadButton } from "./ContractUpload";

/** One change to the work, price or time. Why? shows the words behind it, with a link to its event. */
function WorkRow({ change }: { change: ContractChange }) {
  const money = useMoney();
  const [why, setWhy] = useState(false);
  const figures = changeFigures(money, change.amount, change.days || null);
  return (
    <li className="change-row">
      <div>
        <p><strong>{[change.label, change.number].filter(Boolean).join(" ")}</strong>, {change.title}</p>
        <p className="small quiet">{[change.on && dayLabel(change.on), change.note].filter(Boolean).join(". ")}</p>
      </div>
      <p>{figures || "No price yet"}</p>
      <button type="button" className="btn btn-quiet" aria-expanded={why} onClick={() => setWhy(!why)}>Why?</button>
      {why && (
        <div className="why-panel change-why">
          {change.record ? <p><q>{change.record.quote}</q><br /><Link to={change.record.link}>{change.record.title}, {dayLabel(change.record.date)}</Link></p> : <p>Someone recorded this by hand, so there's no email behind it.</p>}
          <p><Link to={change.event.link}>Open the event: {change.event.title}</Link></p>
        </div>
      )}
    </li>
  );
}

function TermsRow({ amendment }: { amendment: ContractAmendment }) {
  const [why, setWhy] = useState(false);
  return (
    <li className="change-row">
      <div>
        <p><strong>{amendment.title}</strong></p>
        <p className="small quiet">{amendment.on && `Signed on ${formatDate(amendment.on)}`}</p>
        {amendment.dates.length === 0 && <p className="small">It hasn't changed any contract dates.</p>}
        <ul className="small">
          {amendment.dates.map((date) => (
            <li key={date.rule}>{date.label}: {date.from} → {date.to}{date.status === "suggested" && <> (<Link to="/settings?tab=contract-dates">waiting for a manager to accept</Link>)</>}</li>
          ))}
        </ul>
      </div>
      <span />
      <button type="button" className="btn btn-quiet" aria-expanded={why} onClick={() => setWhy(!why)}>Why?</button>
      {why && (
        <div className="why-panel change-why">
          {amendment.dates.map((date) => date.quote && <p key={date.rule}><q>{date.quote}</q></p>)}
          {amendment.chunk_id && <p><Link to={clauseLink(amendment.chunk_id, "")}>Read the amendment</Link></p>}
          {amendment.event && <p><Link to={amendment.event.link}>Open the event: {amendment.event.title}</Link></p>}
        </div>
      )}
    </li>
  );
}

/** The price and completion date in the signed contract. A manager checks them once, and can correct them. */
function Basics({ changes, onDone }: { changes: Changes; onDone?: () => void }) {
  const project = useProject();
  const { suggested } = changes;
  const [price, setPrice] = useState(String(changes.price.original ?? suggested.price?.value ?? ""));
  const [ends, setEnds] = useState(changes.completion.original ?? suggested.completion_on?.value ?? "");
  const save = useProjectMutation(project.id, () => sendJson(projectPath(project.id, "contract/changes/"), "POST", { price: price || null, completion_on: ends || null }));
  return (
    <form className="stack" aria-label="The signed price and date" onSubmit={(event) => { event.preventDefault(); save.mutate(undefined, { onSuccess: () => onDone?.() }); }}>
      {!changes.confirmed && <p>{suggested.price || suggested.completion_on ? "This is what the contract says. Check it, so changes can be shown against it." : "The contract's price and completion date weren't found, so enter them if you want changes shown against them."}</p>}
      <div className="next-form">
        <label className="field">Price when signed<input type="number" min="0" step="0.01" value={price} onChange={(event) => setPrice(event.target.value)} /></label>
        <label className="field">Completion date when signed<input type="date" value={ends} onChange={(event) => setEnds(event.target.value)} /></label>
        <button type="submit" className="btn btn-primary" disabled={save.isPending || (!price && !ends)}>{changes.confirmed ? "Save" : "Yes, that's right"}</button>
      </div>
      {[suggested.price, suggested.completion_on].map((found) => found && <p key={found.clause.quote} className="small"><q>{found.clause.quote}</q> {found.clause.chunk_id && <Link to={clauseLink(found.clause.chunk_id, found.clause.quote)}>{found.clause.label}</Link>}</p>)}
      {save.isError && <Failed error={save.error} />}
    </form>
  );
}

/** Where the price and completion date stand now, in one line. */
export function useStanding(changes: Changes | undefined) {
  const money = useMoney();
  if (!changes) return [];
  const { price, completion } = changes;
  return [
    ...(price.now === null ? [] : [{ name: "Contract price", now: money(price.now), was: price.change ? `${money(price.original!)} when signed` : "As signed" }]),
    ...(completion.now === null ? [] : [{ name: "Completion date", now: formatDate(completion.now), was: completion.days ? `${formatDate(completion.original!)} when signed, ${completion.days} ${completion.days === 1 ? "day" : "days"} added` : "As signed" }]),
  ];
}

/** Everything that has changed since the contract was signed, in two groups. Its own text above is never edited. */
export function ContractChanges({ eventId }: { eventId: string | null }) {
  const project = useProject();
  const found = useContractChanges(project.id);
  const [editing, setEditing] = useState(false);
  const standing = useStanding(found.data);
  if (found.isError) return <Failed error={found.error} />;
  if (!found.data) return null;
  const { work, terms, confirmed, can_manage: manages } = found.data;
  return (
    <section id="changes" aria-labelledby="changes-title" className="contract-changes">
      <h2 id="changes-title">Changes to the contract</h2>
      {standing.length > 0 && !editing && (
        <dl className="standing">
          {standing.map((row) => <div key={row.name}><dt>{row.name}</dt><dd>{row.now}</dd><dd className="small quiet">{row.was}</dd></div>)}
        </dl>
      )}
      {manages && (!confirmed || editing) && <Basics changes={found.data} onDone={() => setEditing(false)} />}
      {manages && confirmed && !editing && <p><button type="button" className="linklike small" onClick={() => setEditing(true)}>Correct what was signed</button></p>}
      <h3>Work, price and time</h3>
      <p className="small quiet">From variation orders and agreed claims. Notice and payment times stay the same.</p>
      {work.length === 0 ? <p>Nothing has changed yet.</p> : <ul className="change-list">{work.map((change) => <WorkRow key={change.id} change={change} />)}</ul>}
      <h3>Terms</h3>
      <p className="small quiet">From amendments both sides have signed.</p>
      {terms.length === 0 ? <p>No amendments have been added.</p> : <ul className="change-list">{terms.map((amendment) => <TermsRow key={amendment.id} amendment={amendment} />)}</ul>}
      {manages && <div className="row"><UploadButton label="Add a signed amendment" amendment eventId={eventId} main={Boolean(eventId)} /></div>}
    </section>
  );
}
