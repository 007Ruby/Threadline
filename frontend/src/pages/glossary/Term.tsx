import { useContext, useLayoutEffect, useRef, useState } from "react";
import { HelpTip } from "../../app/HelpTip";
import { TermsOnPage } from "./TermsOnPage";
import { TERMS, type TermName } from "./terms";

/**
 * The question mark beside a term: what the word means, and nothing about this contract. Where a date comes from is
 * Why?'s job. Each word is explained once on a page, the first time it appears.
 */
export function Term({ name }: { name: TermName }) {
  const page = useContext(TermsOnPage);
  const spot = useRef<HTMLSpanElement>(null);
  const [first, setFirst] = useState(page === null);
  useLayoutEffect(() => (page && spot.current ? page.add({ name, spot: spot.current, show: setFirst }) : undefined), [page, name]);
  const term = TERMS[name];
  return (
    <>
      <span ref={spot} hidden />
      {first && <HelpTip label={term.ask}>{term.means}</HelpTip>}
    </>
  );
}
