import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { projectPath } from "../../api/queries";
import type { TimelineEntry } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { ThreadLine } from "../../app/Thread";
import { dayLabel } from "../../data/dates";
import { downloadFile } from "../../lib/api";
import { PrivateTag, RecordPrivacy } from "../event/RecordPrivacy";
import { MarkAsDocument, MilestoneActions, PublishedRowActions, SentDetails } from "../event/TrailActions";

const HIGHLIGHT_MS = 2000;

/** "Layla Nasser" from "Layla Nasser <l.nasser@engineer.example>". */
const nameOnly = (party: string) => party.replace(/\s*<[^>]*>/g, "").trim() || party;

/** What a record is and who it's with, in a few words: "Received from Layla Nasser". */
export function describe(entry: TimelineEntry) {
  const who = entry.party ? nameOnly(entry.party) : "";
  if (entry.kind === "milestone") return "Milestone";
  if (entry.kind === "receipt") return "Money received";
  if (entry.kind === "published") return "Published, not marked as sent";
  if (entry.sent_as) return `${entry.sent_as.document_label} sent${who ? ` to ${who}` : ""}`;
  if (entry.kind === "email") return entry.direction === "sent" ? `Sent${who ? ` to ${who}` : ""}` : `Received${who ? ` from ${who}` : ""}`;
  return entry.kind === "document" ? "Document" : "Note";
}

function Files({ entry }: { entry: TimelineEntry }) {
  const project = useProject();
  const [failed, setFailed] = useState("");
  if (!entry.files?.length) return null;
  const save = (file: { id: string; filename: string }) => {
    setFailed("");
    downloadFile(projectPath(project.id, `items/${entry.id}/attachments/${file.id}/`), file.filename, "GET")
      .catch(() => setFailed(`${file.filename} couldn't be downloaded. Try again in a moment.`));
  };
  return (
    <p className="trail-files">
      {entry.files.map((file) => <button key={file.id} type="button" className="linklike" onClick={() => save(file)}>{file.filename}</button>)}
      {failed && <span role="alert">{failed}</span>}
    </p>
  );
}

/**
 * What's happened, newest first, tied together by the thread. Only things that happened: what's due is in What's next.
 * Used by events and payments, which differ only in what a document can be marked as.
 */
export function Trail({ entries, home, documents, markLabel, readOnly = false, target, change }: {
  entries: TimelineEntry[]; home: string; documents: Record<string, string>; markLabel: string; readOnly?: boolean; target: string | null;
  // What a row recorded, and how to correct it. Used by payments, whose figures belong to these rows.
  change?: (entry: TimelineEntry) => ReactNode;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(target ? [target] : []));
  const [highlighted, setHighlighted] = useState(target);

  const reveal = (id: string) => {
    setExpanded((current) => new Set(current).add(id));
    setHighlighted(id);
    document.getElementById(`item-${id}`)?.scrollIntoView?.({ block: "center" });
  };
  // A link to a record, from another page or from a Why? on this one, opens it and points it out.
  useEffect(() => {
    if (target) reveal(target);
  }, [target]);
  useEffect(() => {
    if (!highlighted) return;
    const timer = setTimeout(() => setHighlighted(null), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [highlighted]);

  const toggle = (id: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <ol className="trail">
      {entries.map((entry) => {
        const isOpen = expanded.has(entry.id);
        const original = entries.find((candidate) => candidate.id === entry.responds_to_id);
        const correction = isOpen && !readOnly ? change?.(entry) ?? null : null;
        const isRecord = !["milestone", "sent", "published", "receipt"].includes(entry.kind);
        return (
          <li key={entry.id} id={`item-${entry.id}`} className={highlighted === entry.id ? "trail-row highlighted" : "trail-row"}>
            <ThreadLine />
            <div>
              <button type="button" className="trail-head" aria-expanded={isOpen} onClick={() => toggle(entry.id)}>
                {/* The spaces keep words apart when a screen reader reads the row as one line. */}
                <span className="trail-meta">{dayLabel(entry.date)} · {describe(entry)}{entry.private && <>{" "}<PrivateTag entry={entry} /></>}</span>{" "}
                <span className={entry.kind === "milestone" ? "trail-title is-milestone" : "trail-title"}>{entry.title}</span>
              </button>
              {(entry.also_in ?? []).length > 0 && (
                <p className="trail-also">
                  Also in{" "}
                  {entry.also_in!.map((other, index) => (
                    <span key={other.id}>
                      {index > 0 && ", "}
                      <Link to={other.payment_id ? `/payments?payment=${other.payment_id}&item=${entry.id}` : `/events/${other.id}?item=${entry.id}`}>{other.title}</Link>
                    </span>
                  ))}
                </p>
              )}
              {isOpen && (
                <div className="trail-body">
                  {original && <p>Written in response to <button type="button" className="linklike" onClick={() => reveal(original.id)}>{original.title}</button></p>}
                  {entry.body && <p className="prewrap">{entry.body}</p>}
                  <Files entry={entry} />
                  {/* Your own email opens in the Inbox, where it can be answered with Draft response. */}
                  {entry.kind === "email" && entry.mine && <p><Link to={`/?item=${entry.id}`}>Open in Inbox</Link></p>}
                  {correction}
                  {entry.sent_as && <SentDetails entry={entry} />}
                  {entry.kind === "milestone" && !readOnly && correction === null && <MilestoneActions entry={entry} />}
                  {entry.kind === "published" && !readOnly && <PublishedRowActions entry={entry} home={home} />}
                  {entry.kind === "email" && entry.direction === "sent" && !readOnly && <MarkAsDocument entry={entry} home={home} kinds={documents} label={markLabel} />}
                  {isRecord && <RecordPrivacy entry={entry} readOnly={readOnly} />}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
