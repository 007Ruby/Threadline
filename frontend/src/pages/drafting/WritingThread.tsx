import { useState } from "react";
import type { Draft } from "../../api/types";
import { KIND_NOUN } from "./DraftPage";
import { PHRASES } from "./threadWords";

const LEAVE = "This usually takes under a minute. You can leave this page, and the draft will be waiting when it's done.";

/** The orange thread, writing out what the AI is doing. Each phrase is pulled through before the next begins. */
function ThreadWords() {
  const [index, setIndex] = useState(0);
  const phrase = PHRASES[index]!;
  return (
    <div className="thread-words">
      <svg aria-hidden="true" viewBox={`${phrase.width / 2 - 800} -170 1600 340`} onAnimationIteration={() => setIndex((index + 1) % PHRASES.length)}>
        <path d={phrase.d} />
        <path d={phrase.marks} />
      </svg>
      <p className="sr-only">{phrase.words}</p>
    </div>
  );
}

/** While the AI writes. A first draft has the page to itself; a redraft shows it above the version you already have. */
export function WritingThread({ draft }: { draft: Draft }) {
  const first = !draft.version;
  const home = draft.event?.title ?? draft.item?.title;
  return (
    <section className={first ? "writing writing-first" : "writing"} aria-label="The AI is writing">
      <div className="writing-words">
        {first ? <h1>Writing your {KIND_NOUN[draft.kind]}</h1> : <h2>Rewriting your {KIND_NOUN[draft.kind]}</h2>}
        {first && home && <p className="lede">{home}</p>}
      </div>
      <ThreadWords />
      <p role="status" className="writing-words">{first ? LEAVE : "This usually takes under a minute. Changes are paused until it's done."}</p>
    </section>
  );
}
