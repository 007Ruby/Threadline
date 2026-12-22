import { Link } from "react-router-dom";
import { useEventPublished } from "../../api/queries";
import { useProject } from "../../app/ProjectContext";
import { formatDate } from "../../data/dates";
import { KIND_LABEL } from "../drafting/DraftPage";

/** Published claims and RFIs, and shared responses, on this event. Everyone on the project sees these. */
export function EventPublished({ eventId }: { eventId: string }) {
  const project = useProject();
  const published = useEventPublished(project.id, eventId).data ?? [];
  if (published.length === 0) return null;
  return (
    <section className="stack" aria-label="Published">
      <h2>Published</h2>
      <ul className="member-list">
        {published.map((item) => (
          <li key={item.id} className="row">
            <span className="tag">{KIND_LABEL[item.kind]}</span>
            <Link className="doc-name" to={`/published/${item.id}`}>{item.title}</Link>
            <span className="quiet small">
              version {item.number}{item.latest ? "" : " (superseded)"}, by {item.published_by}, {formatDate(item.published_at.slice(0, 10))}
              {item.sent_version && ", sent version added"}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
