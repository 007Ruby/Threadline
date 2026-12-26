import { useState } from "react";
import { useDeadlineSource } from "../../api/queries";
import type { DueWhy } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { Failed, Loading } from "../../app/Status";
import { WhyDue } from "../next/NextBox";

function Fetched({ deadlineId }: { deadlineId: string }) {
  const source = useDeadlineSource(useProject().id, deadlineId, true);
  if (source.isError) return <Failed error={source.error} />;
  return source.data?.why ? <WhyDue why={source.data.why} deadlineId={deadlineId} /> : <Loading />;
}

/** "Why?" beside a due date in a list, such as the Calendar. It opens the same explanation as What's next. */
export function WhyButton({ deadlineId, why }: { deadlineId?: string; why?: DueWhy | null | undefined }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn btn-quiet" aria-expanded={open} aria-label="Why is this due?" onClick={() => setOpen(!open)}>Why?</button>
      {open && (why ? <WhyDue why={why} /> : deadlineId && <Fetched deadlineId={deadlineId} />)}
    </>
  );
}
