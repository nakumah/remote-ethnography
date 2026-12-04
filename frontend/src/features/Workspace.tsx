import { useCallback, useEffect, useState } from "react";
import { Archive, ArrowLeft, BookOpen, Download, MessageCircle, Plus, RefreshCw, Search, Settings, X } from "lucide-react";
import { api, ApiError, errorText } from "../api";
import { participantName, consentLabel } from "../format";
import type { Participant, Session } from "../types";
import CreateParticipant from "./CreateParticipant";
import WorkspaceExport from "./WorkspaceExport";
import WorkspaceSearch from "./WorkspaceSearch";
import StudySettings from "./StudySettings";
import Conversation from "./Conversation";
import ProviderSettings from "./ProviderSettings";
import { Logout } from "./Auth";
import { useToast } from "../Toast";
import WorkspaceBackup from "./WorkspaceBackup";
import "./workspace.css";

type Screen = "conversation" | "create" | "search" | "export" | "study";

/** Coordinate workspace navigation, participant selection, and shared dialogs. */
export default function Workspace({
  session, onSignedOut, onExpired, importDirty, onImportDirtyChange, canLeaveImport,
}: {
  session: Session;
  onSignedOut: (message: string) => void;
  onExpired: () => void;
  importDirty: boolean;
  onImportDirtyChange: (dirty: boolean) => void;
  canLeaveImport: () => boolean;
}) {
  const [participants, setParticipants] = useState<Participant[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [screen, setScreen] = useState<Screen>("conversation");
  const [showProviders, setShowProviders] = useState(false);
  const [providersVisited, setProvidersVisited] = useState(false);
  const [targetMessageId, setTargetMessageId] = useState<string | null>(null);
  const [showBackup, setShowBackup] = useState(false);
  const [deleteStudyTitle, setDeleteStudyTitle] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);
  const notify = useToast();

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api<Participant[]>("/participants")
      .then((data) => {
        if (active) {
          setParticipants(data);
          setSelectedId((current) => current ?? data[0]?.id ?? null);
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) onExpired();
        else setError(errorText(err));
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refresh, onExpired]);

  /** Route authentication errors to sign-in and other errors to the supplied view. */
  const handleError = useCallback((err: unknown, setter: (message: string) => void) => {
    if (err instanceof ApiError && err.status === 401) onExpired();
    else setter(errorText(err));
  }, [onExpired]);

  /** Confirm leaving an unfinished import before changing conversation context. */
  function leaveConversation() {
    if (importDirty && !canLeaveImport()) return false;
    onImportDirtyChange(false);
    return true;
  }

  /** Open a workspace screen after checking for an unfinished import. */
  function openScreen(next: Screen) {
    if (screen !== next && !leaveConversation()) return;
    setShowProviders(false);
    setScreen(next);
    setMobileOpen(next !== "conversation");
  }

  /** Switch to a participant's conversation after checking pending import work. */
  function selectParticipant(participant: Participant) {
    if ((screen !== "conversation" || selectedId !== participant.id || targetMessageId) && !leaveConversation()) return;
    setShowProviders(false);
    setScreen("conversation");
    setSelectedId(participant.id);
    setTargetMessageId(null);
    setMobileOpen(true);
  }

  const filtered = participants.filter((item) => participantName(item).toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const tools = [
    { id: "search" as const, label: "Search workspace", icon: Search },
    { id: "study" as const, label: "Study settings", icon: BookOpen },
    { id: "export" as const, label: "Export", icon: Download },
  ];

  return <div className={`workspace-shell${mobileOpen ? " workspace-mobile-open" : ""}`}>
    <div className="workspace-frame">
      <nav className="workspace-rail" aria-label="Workspace navigation">
        <div className="workspace-brand" aria-label="Remote Ethnography"><MessageCircle aria-hidden="true" /></div>
        <button type="button" className={`workspace-rail-button ${screen === "conversation" && !showProviders ? "active" : ""}`} aria-label="Conversations" title="Conversations" aria-current={screen === "conversation" && !showProviders ? "page" : undefined} onClick={() => openScreen("conversation")}><MessageCircle aria-hidden="true" /></button>
        {tools.map(({ id, label, icon: Icon }) => <button key={id} type="button" className={`workspace-rail-button ${screen === id && !showProviders ? "active" : ""}`} aria-label={label} title={label} aria-current={screen === id && !showProviders ? "page" : undefined} onClick={() => openScreen(id)}><Icon aria-hidden="true" /></button>)}
        <button type="button" className={`workspace-rail-button ${showProviders ? "active" : ""}`} aria-label="Provider settings" title="Provider settings" aria-current={showProviders ? "page" : undefined} onClick={() => { setProvidersVisited(true); setShowProviders(true); setMobileOpen(true); }}><Settings aria-hidden="true" /></button>
        <button type="button" className="workspace-rail-button" aria-label="Backup & restore" title="Backup & restore" onClick={() => setShowBackup(true)}><Archive aria-hidden="true" /></button>
        <div className="workspace-rail-account"><span className="workspace-user" title={`Signed in as ${session.username}`}>{session.username.slice(0, 1).toLocaleUpperCase()}</span><Logout session={session} onSignedOut={onSignedOut} canLeave={canLeaveImport} compact /></div>
      </nav>
      <aside className="workspace-list" aria-labelledby="participants-heading">
        <div className="workspace-list-heading"><div><p className="workspace-kicker">RESEARCH WORKSPACE</p><h1 id="participants-heading">Conversations</h1></div><button type="button" className="workspace-icon-button" aria-label="Add participant" title="Add participant" onClick={() => openScreen("create")}><Plus aria-hidden="true" /></button></div>
        <p className="workspace-list-subtitle">Your participants, all in one place.</p>
        <div className="workspace-list-search"><Search aria-hidden="true" /><label className="visually-hidden" htmlFor="participant-search">Search participants</label><input id="participant-search" type="search" placeholder="Search participants" value={query} onChange={(event) => setQuery(event.target.value)} />{query && <button type="button" aria-label="Clear participant search" onClick={() => setQuery("")}><X aria-hidden="true" /></button>}</div>
        <div className="workspace-list-label"><span>PARTICIPANTS</span><span>{!loading && !error ? filtered.length : ""}</span></div>
        <div className="workspace-participant-list">
          {loading && <p role="status">Loading participants…</p>}
          {error && <div><p className="error" role="alert">{error}</p><button className="button-secondary" type="button" onClick={() => setRefresh((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></div>}
          {!loading && !error && participants.length === 0 && <p>No participants yet. Add one to start a conversation.</p>}
          {!loading && !error && participants.length > 0 && filtered.length === 0 && <p>No matching participants.</p>}
          {!loading && !error && filtered.map((participant) => <button type="button" key={participant.id} className={`workspace-participant ${selectedId === participant.id && screen === "conversation" && !showProviders ? "selected" : ""}`} aria-current={selectedId === participant.id && screen === "conversation" && !showProviders ? "true" : undefined} onClick={() => selectParticipant(participant)}>
            <span className="workspace-avatar" aria-hidden="true">{participantName(participant).slice(0, 1).toLocaleUpperCase()}</span>
            <span className="workspace-participant-copy"><strong>{participantName(participant)}</strong><span>{participant.preferred_language === "fr" ? "French" : "English"} · {consentLabel(participant.consent_status)}</span></span>
          </button>)}
        </div>
        <div className="workspace-list-footer"><BookOpen aria-hidden="true" /><span>Local workspace<br /><strong>Manual WhatsApp workflow</strong></span></div>
      </aside>
      <main className="workspace-main">
        <button className="workspace-mobile-back workspace-icon-button" type="button" aria-label="Back to conversations" onClick={() => setMobileOpen(false)}><ArrowLeft aria-hidden="true" /> <span>Conversations</span></button>
        {providersVisited && <div className="workspace-page" hidden={!showProviders}><ProviderSettings session={session} onError={handleError} onBack={() => setShowProviders(false)} /></div>}
        <div className={screen === "conversation" && selectedId ? "workspace-conversation-host" : screen === "search" ? "workspace-search-host" : "workspace-page"} hidden={showProviders}>
          {screen === "export" ? <WorkspaceExport participants={participants} session={session} onError={handleError} />
            : screen === "search" ? <WorkspaceSearch participants={participants} onError={handleError} onOpen={(result) => {
              setSelectedId(result.participant_id);
              setTargetMessageId(result.kind === "message" ? result.record_id : null);
              setScreen("conversation");
              setMobileOpen(true);
            }} />
            : screen === "study" ? <StudySettings session={session} onError={handleError} onDelete={setDeleteStudyTitle} />
            : screen === "create" ? <CreateParticipant session={session} onError={handleError} onCancel={() => { setScreen("conversation"); setMobileOpen(false); }} onCreated={(participant) => {
              setParticipants((current) => [...current, participant]);
              setSelectedId(participant.id);
              setTargetMessageId(null);
              setScreen("conversation");
              setMobileOpen(true);
              notify("Participant created.");
              setRefresh((n) => n + 1);
            }} />
            : selectedId ? <Conversation key={`${selectedId}:${targetMessageId ?? ""}`} id={selectedId} focusMessageId={targetMessageId} session={session} onError={handleError} onImportDirtyChange={onImportDirtyChange} canDelete={canLeaveImport} onDeleted={() => {
              setParticipants((current) => current.filter((item) => item.id !== selectedId));
              setSelectedId(null);
              setTargetMessageId(null);
              onImportDirtyChange(false);
              setMobileOpen(false);
              notify("Participant permanently deleted.");
            }} onOpenProviderSettings={() => { setProvidersVisited(true); setShowProviders(true); }} onParticipantUpdated={(updated) => setParticipants((current) => current.map((item) => item.id === updated.id ? updated : item))} />
            : <section className="panel empty-panel"><h2>Select a participant</h2><p>Choose a participant from the list, or add a new one to begin.</p></section>}
        </div>
      </main>
    </div>
    {showBackup && <WorkspaceBackup session={session} onError={handleError} onClose={() => setShowBackup(false)} />}
    {deleteStudyTitle !== null && <WorkspaceBackup session={session} onError={handleError} onClose={() => setDeleteStudyTitle(null)} deleteStudy={{
      title: deleteStudyTitle,
      onDeleted: () => {
        setDeleteStudyTitle(null);
        setSelectedId(null);
        setTargetMessageId(null);
        setScreen("conversation");
        setMobileOpen(false);
        onImportDirtyChange(false);
        setRefresh((n) => n + 1);
        notify("Study and participant data permanently deleted.");
      },
    }} />}
  </div>;
}
