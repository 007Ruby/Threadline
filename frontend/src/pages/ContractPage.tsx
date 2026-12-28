import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useContract, useContractChanges, useContractText } from "../api/queries";
import type { ContractChunkText } from "../api/types";
import { useProject } from "../app/ProjectContext";
import { Failed, Loading } from "../app/Status";
import { findQuote } from "../data/quote";
import { ContractChanges, useStanding } from "./contract/ContractChanges";
import { CheckUpload, UploadButton } from "./contract/ContractUpload";

const HIGHLIGHT_MS = 2000;

/** PDFs break lines mid-sentence. Join those lines, but keep blank lines between paragraphs. */
export const reflow = (text: string) => text.replace(/([^\n])\n(?!\n)/g, "$1 ");

function ClauseText({ chunk, quote, flashing }: { chunk: ContractChunkText; quote: string | null; flashing: boolean }) {
  const text = reflow(chunk.text);
  const found = quote ? findQuote(text, quote) : null;
  if (!found || !flashing) return <p className="prewrap">{text}</p>;
  return (
    <p className="prewrap">
      {text.slice(0, found.start)}
      <mark className="quote-flash">{text.slice(found.start, found.end)}</mark>
      {text.slice(found.end)}
    </p>
  );
}

/** The contract's text. ?chunk=<id>&quote=<words> scrolls to a clause and highlights the quoted words. */
export function ContractPage() {
  const project = useProject();
  const contract = useContractText(project.id);
  const about = useContract(project.id);
  const standing = useStanding(useContractChanges(project.id).data);
  const [params] = useSearchParams();
  const target = params.get("chunk");
  const quote = params.get("quote");
  const [flashing, setFlashing] = useState(Boolean(target));
  const loaded = contract.isSuccess;

  const toChanges = params.has("amendment");
  useEffect(() => {
    if (loaded && toChanges) document.getElementById("changes")?.scrollIntoView?.();
  }, [loaded, toChanges]);

  useEffect(() => {
    if (!loaded || !target) return;
    setFlashing(true);
    document.getElementById(`clause-${target}`)?.scrollIntoView?.({ block: "center" });
    const timer = setTimeout(() => setFlashing(false), HIGHLIGHT_MS);
    return () => clearTimeout(timer);
  }, [loaded, target, quote]);

  if (contract.isPending) return <Loading />;
  if (contract.isError) return <Failed error={contract.error} />;
  const parts = contract.data.parts;
  const check = about.data?.to_check;
  const manages = about.data?.can_manage ?? false;
  if (parts.length === 0) {
    return (
      <div className="page record-page">
        <header className="record-header">
          <h1>Contract</h1>
          <p className="purpose">{manages ? "Upload it as a PDF or Word file, and Threadline reads its clauses and dates. Scanned copies can't be read yet." : "No contract has been added to this project yet. A project manager can upload it."}</p>
        </header>
        {check ? <CheckUpload check={check} /> : manages && <div className="row"><UploadButton label="Upload the contract" main /></div>}
      </div>
    );
  }

  return (
    <div className="contract-page">
      <nav className="contract-contents" aria-label="Contract contents">
        <p className="chat-sidebar-label">Contents</p>
        {parts.map((part) => (
          <a key={part.id ?? part.name} href={`#part-${part.id}`}>{part.name}</a>
        ))}
        <a href="#changes"><strong>Changes to the contract</strong></a>
      </nav>
      <article className="contract-text">
        <div className="section-head"><h1>Contract</h1>{manages && !check && <div className="row"><UploadButton label="Upload a new version" /></div>}</div>
        {check && <CheckUpload check={check} />}
        {standing.length > 0 && <p>{standing.map((row) => `${row.name}: ${row.now}`).join(". ")}. <a href="#changes">See what changed</a></p>}
        <p><Link to="/settings?tab=contract-dates">Dates read from this contract, and reading it again</Link></p>
        {parts.map((part) => (
          <section key={part.id ?? part.name} id={`part-${part.id}`} aria-label={part.name}>
            <h2>{part.name}</h2>
            {part.chunks.map((chunk) => (
              <div key={chunk.id} id={`clause-${chunk.id}`} className={flashing && chunk.id === target ? "clause clause-flash" : "clause"}>
                {chunk.heading && <h3>{chunk.heading}</h3>}
                <ClauseText chunk={chunk} quote={chunk.id === target ? quote : null} flashing={flashing} />
              </div>
            ))}
          </section>
        ))}
        <ContractChanges eventId={params.get("amendment")} />
      </article>
    </div>
  );
}
