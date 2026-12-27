import { Term } from "../glossary/Term";
import { Link } from "react-router-dom";
import { projectPath, useDrafts, useProjectMutation, usePublished } from "../../api/queries";
import { HoldButton } from "../../app/HoldButton";
import { LoadingButton } from "../../app/LoadingButton";
import { useProject } from "../../app/ProjectContext";
import { Failed } from "../../app/Status";
import { dayLabel } from "../../data/dates";
import { sendJson } from "../../lib/api";
import { KIND_LABEL, KIND_NOUN } from "../drafting/DraftPage";
import type { TermName } from "../glossary/terms";
import { useStartDraft } from "./EventNext";

const STATUS = { writing: "being written", ready: "draft", failed: "couldn't be written" } as const;
const KINDS = [{ id: "notice", label: "Notice" }, { id: "claim", label: "Claim" }, { id: "rfi", label: "RFI" }] as const;
export const VARIATION_WRITES = [...KINDS, { id: "price", label: "Price and time" }] as const;

/** Write a document whenever you like, whatever What's next says. An event offers a notice, claim or RFI. */
export function WriteButtons({ home, kinds = KINDS }: { home: string; kinds?: readonly { id: TermName & keyof typeof KIND_LABEL; label: string }[] }) {
  const { start, write } = useStartDraft(home);
  return (
    <section className="write-row" aria-label="Write your own">
      <span className="quiet">Or write your own</span>
      {kinds.map((kind) => (
        <span key={kind.id} className="with-help"><LoadingButton type="button" className="btn" pending={start.isPending && start.variables === kind.id} onClick={() => write(kind.id)}>{kind.label}</LoadingButton><Term name={kind.id} /></span>
      ))}
      {start.isError && <Failed error={start.error} />}
    </section>
  );
}

/** Your drafts on an event or payment (home), which only you can see, and what's been published, which everyone can. Folded away. */
export function Documents({ home, readOnly = false }: { home: string; readOnly?: boolean }) {
  const project = useProject();
  const drafts = useDrafts(project.id, home);
  const published = usePublished(project.id, home).data ?? [];
  const remove = useProjectMutation(project.id, (draftId: string) => sendJson(projectPath(project.id, `drafts/${draftId}/`), "DELETE"));
  const mine = readOnly ? [] : drafts.data ?? [];
  if (drafts.isError) return <Failed error={drafts.error} />;
  if (mine.length + published.length === 0) return null;
  return (
    <details className="documents">
      <summary>Drafts and published documents ({mine.length + published.length})</summary>
      <ul>
        {mine.map((draft) => (
          <li key={draft.id}>
            <span>
              <Link to={`/drafts/${draft.id}`}>{draft.title || `Untitled ${KIND_NOUN[draft.kind]}`}</Link>
              <span className="small quiet">{draft.follow_up ? "Follow-up" : KIND_LABEL[draft.kind]}, {STATUS[draft.status]}, started {dayLabel(draft.created_at.slice(0, 10))}. Only you can see it.</span>
            </span>
            <HoldButton label={`delete ${draft.title || "this draft"}`} onConfirm={() => remove.mutate(draft.id)}>Delete</HoldButton>
          </li>
        ))}
        {published.map((item) => (
          <li key={item.id}>
            <span>
              <Link to={`/published/${item.id}`}>{item.title}</Link>
              <span className="small quiet">
                {KIND_LABEL[item.kind]}, published by {item.published_by} on {dayLabel(item.published_at.slice(0, 10))}, version {item.number}
                {item.latest ? "" : " (superseded)"}{item.sent_version && ", sent version added"}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {remove.isError && <Failed error={remove.error} />}
    </details>
  );
}
