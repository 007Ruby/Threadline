import { useState } from "react";
import type { ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LoadingButton } from "../../app/LoadingButton";
import { useSignUp } from "../../auth/session";
import { AccountField, MicrosoftButton } from "./AccountFields";

export function SignUpForm() {
  const navigate = useNavigate();
  const signUp = useSignUp();
  const [fields, setFields] = useState({ username: "", password: "", company_name: "" });
  const set = (key: keyof typeof fields) => (event: ChangeEvent<HTMLInputElement>) =>
    setFields((current) => ({ ...current, [key]: event.target.value }));
  return (
    <form
      className="tl-form"
      aria-labelledby="sign-up-title"
      data-thread="form"
      onSubmit={(event) => {
        event.preventDefault();
        signUp.mutate(fields, { onSuccess: () => navigate("/") });
      }}
    >
      <div className="tl-form-head">
        <h2 id="sign-up-title">Sign up</h2>
        <p>Get started for free</p>
      </div>
      <AccountField
        label="Username" autoComplete="username" value={fields.username} onChange={set("username")}
        help="3 to 30 letters, numbers, dots, dashes or underscores. Colleagues add you to projects with it."
      />
      <AccountField
        label="Password" type="password" autoComplete="new-password" value={fields.password} onChange={set("password")}
        help="At least 10 characters, not a common password."
      />
      <AccountField label="Company name (optional)" autoComplete="organization" value={fields.company_name} onChange={set("company_name")} />
      {signUp.isError && <p className="notice" role="alert">{signUp.error.message}</p>}
      <LoadingButton type="submit" className="tl-btn tl-btn-light" pending={signUp.isPending} disabled={!fields.username || !fields.password}>
        Sign up
      </LoadingButton>
      <MicrosoftButton />
      <Link className="tl-link" to="/sign-in">I already have an account</Link>
    </form>
  );
}
