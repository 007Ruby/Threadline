import { Link } from "react-router-dom";
import type { NextStep } from "../../api/types";
import { LoadingButton } from "../../app/LoadingButton";
import { Failed } from "../../app/Status";
import { KIND_NOUN } from "../drafting/DraftPage";
import { useStartDraft } from "./EventNext";

/** The buttons for a document of your own: write it, carry on with it, or say it's gone. */
export function DocumentButtons({ step, home, open, toggle }: { step: NextStep; home: string; open: boolean; toggle: () => void }) {
  const { start, write } = useStartDraft(home);
  const noun = KIND_NOUN[step.document as keyof typeof KIND_NOUN];
  const { state = "new", draft_id, publication_id } = step.progress ?? {};
  return (
    <>
      {state === "new" && <LoadingButton type="button" className="btn btn-primary" pending={start.isPending} onClick={() => write(step.document!)}>Write the {noun}</LoadingButton>}
      {state === "draft" && <Link className="btn btn-primary" to={`/drafts/${draft_id}`}>Continue the {noun}</Link>}
      {state === "published" && <Link className="btn" to={`/published/${publication_id}`}>Open the {noun}</Link>}
      <button type="button" className={state === "published" ? "btn btn-primary" : "btn"} aria-expanded={open} onClick={toggle}>I've sent it</button>
      {start.isError && <Failed error={start.error} />}
    </>
  );
}
