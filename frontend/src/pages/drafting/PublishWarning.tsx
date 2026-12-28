import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { PublishWarnings } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";

interface Props {
  warnings: PublishWarnings;
  action: string;  // "Publish" or "Share"
  pending: boolean;
  onBack: () => void;
  onConfirm: (shareItems: string[]) => void;
}

/**
 * Shown before publishing when the text copies private wording, cites a record the project can't see, states a figure
 * with no source or uses wording that could cost you.
 * Going back is the default. Publishing anyway is allowed; the server checks again and records the override.
 */
export function PublishWarning({ warnings, action, pending, onBack, onConfirm }: Props) {
  const back = useRef<HTMLButtonElement>(null);
  const [share, setShare] = useState<string[]>([]);
  useEffect(() => back.current?.focus(), []);
  const toggle = (id: string, on: boolean) => setShare((current) => (on ? [...current, id] : current.filter((x) => x !== id)));
  return (
    <div className="modal-backdrop">
      <div
        className="modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="publish-warning-title"
        onKeyDown={(event) => event.key === "Escape" && onBack()}
      >
        <h2 id="publish-warning-title">Check before you {action.toLowerCase()}</h2>
        <p>
          <strong>Who will see it:</strong> {warnings.audience.label} ({warnings.audience.people.join(", ")}).
        </p>
        {warnings.private_wording.length > 0 && (
          <section className="stack" aria-label="Private wording">
            <h3>Copied from private records</h3>
            <ul className="stack warning-list">
              {warnings.private_wording.map((found, index) => (
                <li key={index}>
                  <blockquote className="fact-quote">“{found.wording}”</blockquote>
                  <span className="small quiet">From <Link to={`/?item=${found.item_id}`}>{found.item_title}</Link>, which only you can see.</span>
                </li>
              ))}
            </ul>
            <p className="small">Publishing the text won't share these records, but everyone above will read these words.</p>
          </section>
        )}
        {(warnings.figures?.length ?? 0) > 0 && (
          <section className="stack" aria-label="Figures with no source">
            <h3>Figures with no source</h3>
            <ul className="stack warning-list">
              {warnings.figures!.map((found, index) => <li key={index}><strong>{found.figure}</strong> <span className="small quiet">in “{found.sentence}”</span></li>)}
            </ul>
            <p className="small">These aren't in the event's records, the clauses used or your comments.</p>
          </section>
        )}
        {(warnings.wording?.length ?? 0) > 0 && (
          <section className="stack" aria-label="Wording to check">
            <h3>Wording to check</h3>
            <ul className="stack warning-list">
              {warnings.wording!.map((found, index) => <li key={index}><strong>{found.why}{found.words && <>: “{found.words}”</>}</strong> <span className="small quiet">{found.words ? `in “${found.sentence}”` : found.sentence}</span></li>)}
            </ul>
          </section>
        )}
        {warnings.unshared.length > 0 && (
          <section className="stack" aria-label="Records that aren't shared">
            <h3>Cited records that aren't shared</h3>
            <ul className="stack warning-list">
              {warnings.unshared.map((record) => (
                <li key={record.item_id}>
                  {record.can_share ? (
                    <label className="row">
                      <input type="checkbox" checked={share.includes(record.item_id)} onChange={(event) => toggle(record.item_id, event.target.checked)} />
                      Share “{record.item_title}” with the project
                    </label>
                  ) : (
                    <span>{record.item_title}</span>
                  )}
                </li>
              ))}
            </ul>
            <p className="small">A record that stays unshared keeps its sentence, but loses its link and is left out of downloads.</p>
          </section>
        )}
        <div className="row">
          <button ref={back} type="button" className="btn btn-primary" onClick={onBack}>Go back and edit</button>
          <LoadingButton type="button" className="btn" pending={pending} onClick={() => onConfirm(share)}>{action} anyway</LoadingButton>
        </div>
      </div>
    </div>
  );
}
