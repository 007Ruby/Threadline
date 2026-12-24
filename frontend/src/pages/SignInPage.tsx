import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { microsoftLink, useSignIn, useSignInOptions } from "../auth/session";
import { PRODUCT_NAME } from "../brand";
import { LoadingButton } from "../app/LoadingButton";

export function SignInPage() {
  const navigate = useNavigate();
  const signIn = useSignIn();
  const options = useSignInOptions();
  const [params] = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  return (
    <main className="signin">
      <form
        className="signin-card"
        onSubmit={(event) => {
          event.preventDefault();
          signIn.mutate({ username, password }, { onSuccess: () => navigate("/") });
        }}
      >
        <h1>{PRODUCT_NAME}</h1>
        <label className="field">
          Username
          <input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} />
        </label>
        <label className="field">
          Password
          <input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        {signIn.isError && <p className="notice" role="alert">{signIn.error.message}</p>}
        <LoadingButton type="submit" className="btn btn-primary" pending={signIn.isPending} disabled={!username || !password}>Sign in</LoadingButton>
        {options.data?.microsoft && (
          <>
            <p className="signin-or small quiet">or</p>
            {/* A full page visit: Microsoft's sign-in can't run inside the app. */}
            <a className="btn" href={microsoftLink("signin")}>Sign in with Microsoft</a>
          </>
        )}
        {params.get("microsoft") === "failed" && (
          <p className="notice" role="alert">Microsoft sign-in didn’t finish. Try again, or use your username and password.</p>
        )}
        <p className="small">New here? <Link to="/sign-up">Create an account</Link></p>
      </form>
    </main>
  );
}
