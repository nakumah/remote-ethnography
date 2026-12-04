import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, ApiError, errorText, getSession } from "./api";
import type { AuthStatus, Session } from "./types";
import { AuthForm } from "./features/Auth";
import Workspace from "./features/Workspace";

/** Restore a local session and route between authentication and the workspace. */
export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [mode, setMode] = useState<"loading" | "setup" | "login" | "ready" | "error">("loading");
  const [startupError, setStartupError] = useState("");
  const [notice, setNotice] = useState("");
  const [importDirty, setImportDirty] = useState(false);

  useEffect(() => {
    if (!importDirty) return;
    /** Warn before leaving while an import review has unsaved selections. */
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [importDirty]);

  /** Check setup and session state, reporting unexpected startup errors. */
  const initialize = useCallback(async () => {
    setMode("loading");
    setStartupError("");
    try {
      const status = await api<AuthStatus>("/auth/status");
      if (status.setup_required) {
        setMode("setup");
        return;
      }
      try {
        const existing = await getSession();
        setSession(existing);
        setMode("ready");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          setMode("login");
        } else {
          throw error;
        }
      }
    } catch (error) {
      setStartupError(errorText(error));
      setMode("error");
    }
  }, []);

  useEffect(() => {
    void initialize();
  }, [initialize]);

  /** Reset session and import state and display the sign-in screen. */
  const signedOut = useCallback((message: string) => {
    setSession(null);
    setImportDirty(false);
    setNotice(message);
    setMode("login");
  }, []);
  /** Return to sign-in when the session expires. */
  const expired = useCallback(() => signedOut("Your session has expired. Please sign in again."), [signedOut]);

  /** Confirm navigation away from an unfinished import review. */
  function canLeaveImport() {
    return !importDirty || window.confirm("Your WhatsApp import review is unfinished. Leave and discard the current file selection and sender mappings?");
  }

  if (mode === "ready" && session) {
    return <Workspace session={session} onSignedOut={signedOut} onExpired={expired} importDirty={importDirty} onImportDirtyChange={setImportDirty} canLeaveImport={canLeaveImport} />;
  }

  return (
    <div className="app-shell">
      <header className="site-header">
        <div className="header-inner">
          <div>
            <p className="eyebrow">Local research workspace</p>
            <h1>Remote Ethnography</h1>
          </div>
        </div>
      </header>
      <main className="main-content">
        {mode === "loading" && <p role="status">Checking your local session…</p>}
        {mode === "error" && (
          <section className="panel narrow" aria-labelledby="startup-heading">
            <h2 id="startup-heading">Unable to open workspace</h2>
            <p className="error" role="alert">{startupError}</p>
            <button type="button" onClick={() => void initialize()}><RefreshCw aria-hidden="true" />Try again</button>
          </section>
        )}
        {(mode === "login" || mode === "setup") && (
          <AuthForm
            mode={mode}
            notice={notice}
            onCheckSetup={() => void initialize()}
            onAuthenticated={(next) => {
              setNotice("");
              setSession(next);
              setMode("ready");
            }}
          />
        )}
      </main>
      <footer>Local workspace · Manual WhatsApp workflow</footer>
    </div>
  );
}
