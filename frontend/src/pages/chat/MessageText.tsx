import { useState, type ReactNode } from "react";
import Markdown, { defaultUrlTransform, type Components } from "react-markdown";
import { Link } from "react-router-dom";
import remarkGfm from "remark-gfm";
import type { Citation } from "../../api/types";

const MARKER = /\[([CEIN]\d+)\]/g;
const CITE = "cite:";

function citationLink(citation: Citation): string | null {
  // A contract citation opens its clause on the Contract page, highlighted.
  if (citation.kind === "clause" && citation.chunk_id) return `/contract?chunk=${citation.chunk_id}`;
  if (citation.kind === "event" && citation.event_id) return `/events/${citation.event_id}`;
  if (citation.kind === "item" && citation.event_id) return `/events/${citation.event_id}?item=${citation.item_id}`;
  if (citation.kind === "item") return `/?item=${citation.item_id}`;
  return null;
}

/** Turn each [C1] the server knows into a Markdown link with a cite: address, so it can be drawn as a citation. */
export function markCitations(content: string, keys: Set<string>) {
  return content.replace(MARKER, (whole, key: string) => (keys.has(key) ? `[\\[${key}\\]](${CITE}${key})` : whole));
}

// Only cite: addresses are added to the default list of safe links. Everything else is filtered as normal.
const urlTransform = (url: string) => (url.startsWith(CITE) ? url : defaultUrlTransform(url));

/** Shows an answer as formatted Markdown, with each [C1]-style marker as a link or an expandable quote. */
export function MessageText({ content, citations }: { content: string; citations: Citation[] }) {
  const [open, setOpen] = useState<Citation | null>(null);
  const byKey = new Map(citations.map((citation) => [citation.key, citation]));

  const cite = (key: string, children: ReactNode) => {
    const citation = byKey.get(key)!;
    const to = citationLink(citation);
    // A private source carries a lock, so every use of it stands out in the answer.
    const label = citation.private ? <>🔒{children}</> : children;
    const title = citation.private ? `${citation.label} (only you can see this)` : citation.label;
    if (to) return <Link to={to} className={citation.private ? "cite cite-private" : "cite"} title={title}>{label}</Link>;
    return (
      <button type="button" className={citation.private ? "cite cite-private" : "cite"} title={title} aria-expanded={open === citation} onClick={() => setOpen(open === citation ? null : citation)}>
        {label}
      </button>
    );
  };

  const components: Components = {
    a: ({ href = "", children }) =>
      href.startsWith(CITE) ? cite(href.slice(CITE.length), children) : <a href={href} target="_blank" rel="noreferrer noopener">{children}</a>,
  };

  return (
    <div className="markdown">
      {/* Raw HTML in an answer is shown as text, never run, because react-markdown ignores it by default. */}
      <Markdown remarkPlugins={[remarkGfm]} components={components} urlTransform={urlTransform}>
        {markCitations(content, new Set(byKey.keys()))}
      </Markdown>
      {open && (
        <blockquote className="cite-excerpt">
          <strong>{open.label}</strong>
          <span className="prewrap">{open.excerpt}</span>
        </blockquote>
      )}
    </div>
  );
}
