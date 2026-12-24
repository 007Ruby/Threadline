import { useState } from "react";
import { Link } from "react-router-dom";
import { projectPath, useDraftHistory, useProjectMutation } from "../../api/queries";
import type { Draft, Publication, PublishWarnings } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { useToast } from "../../app/Toast";
import { formatDate } from "../../data/dates";
import { ApiError, sendJson } from "../../lib/api";
import { DownloadClaim } from "./DownloadClaim";
import { PublishWarning } from "./PublishWarning";

const HISTORY_LABEL: Record<string, string> = {
  "draft.started": "Started", "draft.redraft_requested": "Redraft asked for", "draft.fact_rejected": "Fact rejected",
  "draft.fact_restored": "Rejection undone", "draft.file_added": "File added", "draft.published": "Published",
  "draft.sent_version_added": "Sent version added",
};

/** Why a response can't be shared yet, or null when it can. */
function shareBlocked(draft: Draft) {
  if (draft.kind !== "response" || !draft.item) return null;
  if (draft.item.events.length === 0) return "File the email under an event to share this response.";
  if (draft.item.private) return "Share the email with the project to share this response.";
  return null;
}

/** Publish a claim or RFI, or share a response, with the server's warnings in a popup. */
export function PublishPanel({ draft }: { draft: Draft }) {
  const project = useProject();
  const toast = useToast();
  const [warnings, setWarnings] = useState<PublishWarnings | null>(null);
  const action = draft.kind === "response" ? "Share" : "Publish";
  const blocked = shareBlocked(draft);
  const publish = useProjectMutation(project.id, (body: { override?: boolean; share_items?: string[] }) =>
    sendJson<Publication>(projectPath(project.id, `drafts/${draft.id}/publish/`), "POST", body),
  );
  const run = (body: { override?: boolean; share_items?: string[] }) =>
    publish.mutate(body, {
      onSuccess: (published) => {
        setWarnings(null);
        toast({ message: `${action === "Share" ? "Shared" : "Published"} version ${published.number}. Threadline never sends anything.` });
      },
      onError: (error) => {
        // 409: the server found something to check. Show it, with going back as the default.
        if (error instanceof ApiError && error.status === 409) setWarnings(error.data?.warnings as PublishWarnings);
      },
    });
  const conflict = publish.error instanceof ApiError && publish.error.status === 409;
  return (
    <section className={draft.status === "writing" ? "panel is-locked" : "panel"} aria-label={action === "Share" ? "Share with the project" : "Publish"}>
      <h2>{action === "Share" ? "Share with the project" : "Publish"}</h2>
      <p className="quiet small">
        {action === "Share"
          ? "Only you can see this response until you share it. It then appears on its email's event."
          : "Only you can see this until you publish it. A published version is fixed, and everyone on the project can read it."}
      </p>
      {blocked && <p className="small">{blocked}</p>}
      <div>
        <LoadingButton type="button" className="btn" pending={publish.isPending && !warnings} disabled={Boolean(blocked) || draft.status === "writing"} onClick={() => run({})}>
          {action === "Share" ? "Share response" : `Publish ${draft.kind === "rfi" ? "RFI" : "claim"}`}
        </LoadingButton>
      </div>
      {publish.isError && !conflict && <Failed error={publish.error} />}
      {draft.publications.length > 0 && (
        <ul className="member-list" aria-label="Published versions">
          {draft.publications.map((published) => (
            <li key={published.id} className="row small">
              <Link to={`/published/${published.id}`}>Published version {published.number}</Link>
              <span className="quiet">from draft version {published.version}, {formatDate(published.published_at.slice(0, 10))}</span>
            </li>
          ))}
        </ul>
      )}
      {draft.kind !== "response" && draft.publications.length > 0 && (
        <DownloadClaim publicationId={draft.publications.at(-1)!.id} kind={draft.kind} />
      )}
      {warnings && (
        <PublishWarning
          warnings={warnings}
          action={action}
          pending={publish.isPending}
          onBack={() => setWarnings(null)}
          onConfirm={(shareItems) => run({ override: true, share_items: shareItems })}
        />
      )}
      <DraftHistory draftId={draft.id} />
    </section>
  );
}

/** The draft's history. Private details of an override are shown to you alone. */
function DraftHistory({ draftId }: { draftId: string }) {
  const project = useProject();
  const history = useDraftHistory(project.id, draftId);
  if (!history.data?.length) return null;
  return (
    <details className="small">
      <summary>History</summary>
      <ol className="stack history">
        {history.data.map((entry, index) => (
          <li key={index}>
            {HISTORY_LABEL[entry.action] ?? entry.action} by {entry.by}, {formatDate(entry.at.slice(0, 10))}
            {typeof entry.changes.warning_count === "number" && entry.changes.warning_count > 0 && ` after ${entry.changes.warning_count} warning${entry.changes.warning_count === 1 ? "" : "s"}`}
            {entry.private_details && entry.private_details.private_wording.length > 0 && (
              <ul className="quiet">
                {entry.private_details.private_wording.map((found, i) => <li key={i}>“{found.wording}” from {found.item_title}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
