import { useAiProblems } from "../api/queries";
import { Failed } from "../app/Status";

/** What the AI got wrong in this project. Each answer here was thrown away before anyone saw it. */
export function AiChecks({ projectId }: { projectId: string }) {
  const found = useAiProblems(projectId);
  if (found.isError) return <Failed error={found.error} />;
  if (!found.data) return null;
  const { problems, days } = found.data;
  const silent = problems.filter((row) => row.problem === "The AI didn't answer").reduce((sum, row) => sum + row.count, 0);
  const thrown = problems.reduce((sum, row) => sum + row.count, 0) - silent;
  return (
    <section className="panel" aria-label="AI checks">
      <h2>AI checks</h2>
      <p>Every AI answer is checked against your emails and contract before you see it. In the last {days} days, {thrown === 0 ? "none were" : thrown === 1 ? "1 was" : `${thrown} were`} thrown away{silent > 0 && <>, and the AI didn't answer {silent === 1 ? "once" : `${silent} times`}</>}.</p>
      {problems.length > 0 && (
        <details>
          <summary>Why</summary>
          <ul>{problems.map((row) => <li key={row.area + row.problem}>{row.problem}: {row.count} ({row.area.toLowerCase()})</li>)}</ul>
        </details>
      )}
    </section>
  );
}
