import { Navigate, Outlet, useLocation } from "react-router-dom";
import { LandingPage } from "../pages/landing/LandingPage";
import { useSession } from "./session";

export function RequireAuth() {
  const session = useSession();
  const { pathname, search } = useLocation();
  if (session.isPending) return <p className="main quiet">Loading your account…</p>;
  if (session.isError) {
    return <p className="main">The server could not be reached. Check your connection and reload this page.</p>;
  }
  if (!session.data) {
    // Visitors see the landing page. A link to something in the app, including "/?item=…", still asks them to sign in.
    return pathname === "/" && !search ? <LandingPage /> : <Navigate to="/sign-in" replace />;
  }
  return <Outlet />;
}
