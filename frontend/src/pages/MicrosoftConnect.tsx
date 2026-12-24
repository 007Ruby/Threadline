import { useSearchParams } from "react-router-dom";
import { microsoftLink, useSession, useSignInOptions } from "../auth/session";

const MESSAGES: Record<string, string> = {
  connected: "Microsoft is connected. You can now sign in with either.",
  taken: "That Microsoft account is already connected to another Threadline account.",
};

/** Connect Microsoft to a username account, so either can sign in. Accounts are never matched by email. */
export function MicrosoftConnect() {
  const options = useSignInOptions();
  const session = useSession();
  const [params] = useSearchParams();
  if (!options.data?.microsoft) return null;
  const message = MESSAGES[params.get("microsoft") ?? ""];
  return (
    <section className="panel" aria-label="Microsoft sign-in">
      <h2>Microsoft sign-in</h2>
      {message && <p className="small" role="status">{message}</p>}
      {session.data?.microsoft_connected ? (
        <p className="small">Connected. You can sign in with Microsoft or with your username and password.</p>
      ) : (
        <>
          <p className="quiet small">Sign in with your work Microsoft account as well as your username. Threadline never reads your email.</p>
          <div><a className="btn" href={microsoftLink("connect")}>Connect Microsoft</a></div>
        </>
      )}
    </section>
  );
}
