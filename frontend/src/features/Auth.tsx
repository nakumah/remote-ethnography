import { useState } from "react";
import { LogIn, LogOut, RefreshCw, UserPlus } from "lucide-react";
import type { FormEvent } from "react";
import { api, ApiError, errorText, getSession } from "../api";
import type { Session } from "../types";

/** Present first-run account setup or researcher sign-in. */
export function AuthForm({ mode, notice, onCheckSetup, onAuthenticated }: {
  mode: "setup" | "login";
  notice: string;
  onCheckSetup: () => void;
  onAuthenticated: (session: Session) => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  /** Submit credentials and load the resulting authenticated session. */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setPassword("");
      const current = await getSession();
      onAuthenticated(current);
    } catch (err) {
      setPassword("");
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel narrow" aria-labelledby="auth-heading">
      <p className="eyebrow">{mode === "setup" ? "First run" : "Welcome back"}</p>
      <h2 id="auth-heading">{mode === "setup" ? "Set up your researcher account" : "Sign in"}</h2>
      <p>{mode === "setup"
        ? "Create the single researcher account for this local workspace."
        : "Sign in to access your local research workspace."}</p>
      {notice && <p className="success" role="status">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <form onSubmit={submit} className="form-stack">
        <label htmlFor="username">Username</label>
        <input id="username" autoComplete="username" maxLength={128} required value={username} onChange={(e) => setUsername(e.target.value)} />
        <label htmlFor="password">Password</label>
        {mode === "setup" && <span id="password-hint" className="optional">Use at least 12 characters.</span>}
        <input id="password" type="password" autoComplete={mode === "setup" ? "new-password" : "current-password"} aria-describedby={mode === "setup" ? "password-hint" : undefined} minLength={mode === "setup" ? 12 : undefined} maxLength={1024} required value={password} onChange={(e) => setPassword(e.target.value)} />
        <button disabled={busy} type="submit">{mode === "setup" ? <UserPlus aria-hidden="true" /> : <LogIn aria-hidden="true" />}{busy ? "Please wait…" : mode === "setup" ? "Create account" : "Sign in"}</button>
      </form>
      {mode === "setup" && <button className="button-secondary setup-retry" type="button" disabled={busy} onClick={onCheckSetup}><RefreshCw aria-hidden="true" />Check account status</button>}
    </section>
  );
}

/** Offer sign-out while respecting the caller's pending-work guard. */
export function Logout({ session, onSignedOut, canLeave, compact = false }: { session: Session; onSignedOut: (message: string) => void; canLeave: () => boolean; compact?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  /** End the session and report errors or an already-expired session. */
  async function logout() {
    if (!canLeave()) return;
    setBusy(true);
    setError("");
    try {
      await api("/auth/logout", { method: "POST" }, session.csrf_token);
      onSignedOut("You have signed out.");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onSignedOut("Your session has expired. Please sign in again.");
      else setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className={`logout${compact ? " logout-compact" : ""}`}>
      <button className="button-secondary" type="button" disabled={busy} title={busy ? "Signing out…" : "Sign out"} onClick={() => void logout()}><LogOut aria-hidden="true" /><span>{busy ? "Signing out…" : "Sign out"}</span></button>
      {error && <span className="error" role="alert">{error}</span>}
    </div>
  );
}
