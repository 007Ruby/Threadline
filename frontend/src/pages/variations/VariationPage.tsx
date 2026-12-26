import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { projectPath, useProjectMutation, useVariation } from "../../api/queries";
import type { VariationDetail } from "../../api/types";
import { HoldButton } from "../../app/HoldButton";
import { useProject } from "../../app/ProjectContext";
import { References } from "../../app/References";
import { Failed, Loading } from "../../app/Status";
import { ThreadSteps, type ThreadStep } from "../../app/Thread";
import { useToast } from "../../app/Toast";
import { dayLabel } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { Documents, WriteButtons } from "../event/EventDrafts";
import { AddDueDateForm, AddNoteForm, MarkSentForm, VARIATION_DOCUMENTS } from "../event/TrailActions";
import { Term } from "../glossary/Term";
import { useMoney } from "../payments/money";
import { AddPanel } from "../trail/AddPanel";
import { Trail } from "../trail/Trail";
import { correctionFor, DetailsChange } from "./Corrections";
import { changeFigures } from "./figures";
import { useVariationAction, VariationNext } from "./VariationNext";

const WRITE = [{ id: "price", label: "Price and time" }, { id: "rfi", label: "RFI" }] as const;

function steps(variation: VariationDetail): ThreadStep[] {
  const { instructed_on: told, in_writing: written, asked, answer, agreed, payment, stage } = variation;
  const day = (on: string | null, none: string) => (on ? dayLabel(on) : none);
  const nothingToPay = Boolean(answer) && !Number(agreed.amount);
  return [
    { key: "instructed", label: written ? "Instructed" : "Told verbally", help: <Term name="variation" />, done: written || Boolean(told), note: day(told, "No date recorded") },
    { key: "price", label: "Price and time sent", help: <Term name="price" />, done: Boolean(asked.on), note: day(asked.on, answer ? "Not recorded" : "Not yet") },
    { key: "answer", label: answer === "less" ? "Not agreed" : "Agreed", help: <Term name="answer" />, done: Boolean(answer), note: day(agreed.on, stage === "answer" ? "With the Engineer" : "Not yet") },
    { key: "paid", label: "Added to a payment", done: Boolean(payment) || nothingToPay, note: payment?.month ?? (nothingToPay ? "Nothing to add" : answer ? "Once the work is done" : "Once it's agreed") },
  ];
}

function sentence({ asked, answer, agreed }: VariationDetail, money: (value: number) => string) {
  const wanted = changeFigures(money, asked.amount, asked.days);
  const given = changeFigures(money, agreed.amount, agreed.days);
  const said = wanted ? [`You asked for ${wanted}.`] : [];
  if (answer) said.push(given ? `The Engineer agreed ${given}.` : answer === "agreed" ? "The Engineer agreed." : "The Engineer didn't agree any of it.");
  return said.join(" ");
}

/** One change to the work: how far it's got, what it needs next, and what's happened. */
export function VariationPage() {
  const project = useProject();
  const money = useMoney();
  const navigate = useNavigate();
  const toast = useToast();
  const { variationId = "" } = useParams();
  const [params] = useSearchParams();
  const [editing, setEditing] = useState(false);
  const found = useVariation(project.id, variationId);
  const act = useVariationAction(variationId);
  const bin = useProjectMutation(project.id, () => sendJson(projectPath(project.id, `variations/${variationId}/`), "DELETE"));
  const restore = useProjectMutation(project.id, (fileId: string) => sendJson(projectPath(project.id, `events/${fileId}/restore/`), "POST"));
  if (found.isPending) return <Loading />;
  if (found.isError) return <p>This variation couldn't be opened. <Link to="/variations">Go back to Variations</Link></p>;
  const variation = found.data;
  const { title, binned, closed_on: closed, event } = variation;
  const home = `variations/${variation.id}`;
  const said = sentence(variation, money);
  const records = variation.timeline.filter((entry) => !["milestone", "sent", "published"].includes(entry.kind) && !entry.private);
  const close = () => act.mutate({ action: "close" }, { onSuccess: () => toast({ message: `Closed “${title}”.`, onAction: () => act.mutate({ action: "reopen" }) }) });
  const putBack = () => restore.mutate(variation.file_id, { onSuccess: () => toast({ message: `Restored “${title}”.` }) });
  const moveToBin = () => bin.mutate(undefined, {
    onSuccess: () => {
      toast({ message: `Moved “${title}” to the Bin.`, onAction: putBack });
      navigate("/variations");
    },
  });
  const error = act.error ?? bin.error ?? restore.error;
  return (
    <div className="page record-page">
      <div className="page-top">
        <Link className="back-link" to={binned ? "/bin" : "/variations"}>{binned ? "Back to the Bin" : "All variations"}</Link>
        {!binned && (
          <div className="page-corner">
            <button type="button" className="btn btn-quiet" aria-expanded={editing} onClick={() => setEditing(!editing)}>Change details</button>
            <button type="button" className="btn btn-quiet" onClick={closed ? () => act.mutate({ action: "reopen" }) : close}>{closed ? "Reopen variation" : "Close variation"}</button>
            {project.can_manage && <HoldButton label="move this variation to the Bin" onConfirm={moveToBin}>Move to Bin</HoldButton>}
          </div>
        )}
      </div>
      {binned && (
        <div className="bin-banner" role="note">
          <p>This variation is in the Bin. Its records are kept, but nothing can be added until it's restored.</p>
          {project.can_manage && <button type="button" className="btn" onClick={putBack}>Restore</button>}
        </div>
      )}
      {error && <Failed error={error} />}
      {editing && !binned && <div className="add-panel"><DetailsChange variation={variation} onDone={() => setEditing(false)} /></div>}
      <header className="record-header">
        <h1>{title}</h1>
        {variation.reference && <p className="quiet">{variation.reference}</p>}
        {variation.description && <p className="lede">{variation.description}</p>}
        {said && <p className="lede">{said}</p>}
        {event && <p>{variation.answer === "less" ? "What isn't agreed is claimed in the event" : "Its notice and claim are in the event"} <Link to={`/events/${event.id}`}>{event.title}</Link></p>}
        <References references={variation.references.filter((reference) => reference !== variation.reference)} />
      </header>
      <div className="payment-steps"><ThreadSteps label="How far this variation has got" steps={steps(variation)} /></div>
      {!binned && <VariationNext variation={variation} />}
      {!binned && <WriteButtons home={home} kinds={WRITE} />}
      <Documents home={home} readOnly={binned} />
      <section className="happened" aria-label="What's happened">
        {binned ? <h2>What's happened</h2> : (
          <AddPanel
            choices={[
              { key: "note", label: "A note or file", form: (done) => <AddNoteForm home={home} onDone={done} /> },
              { key: "sent", label: "Something you sent", form: (done) => <MarkSentForm home={home} kinds={VARIATION_DOCUMENTS} onDone={done} /> },
              { key: "due", label: "A due date", form: (done) => <AddDueDateForm home={home} records={records} onDone={done} /> },
            ]}
          />
        )}
        {variation.timeline.length === 0 && <p className="quiet">Nothing yet. File an email here from the Inbox, or add something yourself.</p>}
        <Trail entries={variation.timeline} home={home} documents={VARIATION_DOCUMENTS} markLabel="Mark as your price, confirmation or RFI" readOnly={binned}
          target={params.get("item")} change={(entry) => correctionFor(variation, entry)} />
      </section>
    </div>
  );
}
