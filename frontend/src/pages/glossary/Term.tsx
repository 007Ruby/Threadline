import { Link } from "react-router-dom";
import { useContractDates } from "../../api/queries";
import { HelpTip } from "../../app/HelpTip";
import { useProject } from "../../app/ProjectContext";
import { periodWords } from "../contractDates/words";
import { clauseLink } from "../sources/SourceDetails";
import { TERMS, type TermName } from "./terms";

/** What this project's own contract says about it. Quiet until someone has accepted the date. */
function InYourContract({ rule }: { rule: string }) {
  const project = useProject();
  const date = useContractDates(project.id).data?.dates.find((row) => row.rule === rule);
  if (!date || (date.status !== "confirmed" && date.status !== "change_suggested") || date.state === "not_found") return null;
  return (
    <>
      {" "}<strong>In your contract:</strong> {date.state === "no_fixed_period" ? "no fixed period" : periodWords(date)}.
      {date.clause?.chunk_id && <>{" "}<Link to={clauseLink(date.clause.chunk_id, date.clause.quote)}>See the clause</Link></>}
    </>
  );
}

/** The question mark beside a term: what it means, then the period in this project's contract. */
export function Term({ name }: { name: TermName }) {
  const term: { ask: string; means: string; rule?: string } = TERMS[name];
  return (
    <HelpTip label={term.ask}>
      {term.means}
      {term.rule && <InYourContract rule={term.rule} />}
    </HelpTip>
  );
}
