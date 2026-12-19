/** Document references such as EI-047 or IPC 7, found in a record or across an event's records. */
export function References({ references }: { references?: string[] | undefined }) {
  if (!references?.length) return null;
  return (
    <p className="references" aria-label="References">
      <span className="quiet small">References</span>
      {references.map((reference) => <span key={reference} className="chip reference">{reference}</span>)}
    </p>
  );
}
