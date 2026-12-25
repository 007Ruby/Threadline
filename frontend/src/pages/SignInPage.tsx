import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useSignIn } from "../auth/session";
import { LoadingButton } from "../app/LoadingButton";
import { AccountField, MicrosoftButton } from "./landing/AccountFields";
import { AccountPage } from "./landing/AccountPage";

export function SignInPage() {
  const navigate = useNavigate();
  const signIn = useSignIn();
  const [params] = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  return (
    <AccountPage>
      <form
        className="tl-form"
        onSubmit={(event) => {
          event.preventDefault();
          signIn.mutate({ username, password }, { onSuccess: () => navigate("/") });
        }}
      >
        <h1>Pick up the thread</h1>
        <AccountField label="Username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} />
        <AccountField label="Password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
        {signIn.isError && <p className="notice" role="alert">{signIn.error.message}</p>}
        <LoadingButton type="submit" className="tl-btn tl-btn-light" pending={signIn.isPending} disabled={!username || !password}>Sign in</LoadingButton>
        <MicrosoftButton />
        {params.get("microsoft") === "failed" && (
          <p className="notice" role="alert">Microsoft sign-in didn’t finish. Try again, or use your username and password.</p>
        )}
        <Link className="tl-link" to="/sign-up">Sign up instead</Link>
      </form>
    </AccountPage>
  );
}
