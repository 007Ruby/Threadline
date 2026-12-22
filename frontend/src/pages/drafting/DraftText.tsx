import type { Draft, DraftSentence } from "../../api/types";

/** Why a sentence is marked, in words, for screen readers and the tooltip. */
function markLabel(sentence: DraftSentence) {
  if (sentence.rejected) return "Uses a fact you rejected";
  if (sentence.from_comments) return "Unsourced: from your comments";
  if (sentence.unsourced) return "Unsourced: nothing on file supports this";
  return undefined;
}

function Sentence({ sentence }: { sentence: DraftSentence }) {
  const label = markLabel(sentence);
  const classes = ["sentence", sentence.rejected && "sentence-rejected", !sentence.rejected && sentence.unsourced && "sentence-unsourced"];
  return (
    <span className={classes.filter(Boolean).join(" ")} title={label}>
      {sentence.text}
      {label && <span className="sr-only"> ({label})</span>}
      {sentence.facts.map((key) => (
        // Each fact links to its card, which links on to the exact record or clause.
        <a key={key} className="fact-chip" href={`#fact-${key}`} aria-label={`Fact ${key}`}>{key}</a>
      ))}{" "}
    </span>
  );
}

/** The AI's draft, read-only: changes go through rejections and comments, then Redraft. */
export function DraftText({ draft }: { draft: Draft }) {
  if (!draft.version) return null;
  return (
    <article className="draft-text" aria-label="Draft">
      {draft.version.sections.map((section, index) => (
        <section key={index} className="draft-section">
          {section.heading && <h3>{section.heading}</h3>}
          <p>{section.sentences.map((sentence) => <Sentence key={sentence.id} sentence={sentence} />)}</p>
        </section>
      ))}
    </article>
  );
}

/** The draft as plain text, for pasting into an email or letter. */
export function draftAsText(draft: Draft) {
  const sections = draft.version?.sections ?? [];
  return sections
    .map((section) => [section.heading, section.sentences.filter((s) => !s.rejected).map((s) => s.text).join(" ")].filter(Boolean).join("\n"))
    .join("\n\n");
}
