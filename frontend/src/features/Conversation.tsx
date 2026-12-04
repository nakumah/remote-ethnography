import { useEffect, useRef, useState } from "react";
import { ArrowDownToLine, ChevronLeft, ChevronRight, Eye, EyeOff, FileCheck, FileUp, Images, Info, Languages, MessageSquare, NotebookPen, PanelRightClose, PanelRightOpen, RefreshCw, Save, Trash2, UserRound, X } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import { consentLabel, displayDate, participantName } from "../format";
import type { Message, Participant, Session, TimelinePage } from "../types";
import Workflow from "../Workflow";
import type { Artifact } from "../Workflow";
import ParticipantDetails from "./ParticipantDetails";
import ResearchNotes from "./ResearchNotes";
import WhatsAppImportReview from "./WhatsAppImportReview";
import { useToast } from "../Toast";
import { MediaUpload, MediaViewer } from "./Media";
import MediaRepository from "./MediaRepository";
import MessagePicker from "./MessagePicker";
import DeleteConversationRecords from "./DeleteConversationRecords";
import type { DeletionSelection } from "./DeleteConversationRecords";
import ActionMenu from "./ActionMenu";
import ParticipantContext from "./ParticipantContext";

type View = "conversation" | "participant" | "notes" | "workflow" | "media";

/** Coordinate a participant's conversation, research, media, and workflow views. */
export default function Conversation({ id, focusMessageId, session, onError, onParticipantUpdated, onImportDirtyChange, onOpenProviderSettings, canDelete, onDeleted }: {
  id: string;
  focusMessageId: string | null;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onParticipantUpdated: (participant: Participant) => void;
  onImportDirtyChange: (dirty: boolean) => void;
  onOpenProviderSettings: () => void;
  canDelete: () => boolean;
  onDeleted: () => void;
}) {
  const [participant, setParticipant] = useState<Participant | null>(null);
  const [page, setPage] = useState<TimelinePage | null>(null);
  const [pageRequest, setPageRequest] = useState<{ offset?: number; latest?: boolean; focusId?: string }>(
    focusMessageId ? { focusId: focusMessageId } : { latest: true },
  );
  const [pageRefresh, setPageRefresh] = useState(0);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [pageLoading, setPageLoading] = useState(true);
  const [pageError, setPageError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState<View>("conversation");
  const [contextOpen, setContextOpen] = useState(true);
  const [composerVisible, setComposerVisible] = useState(true);
  const [sender, setSender] = useState("participant");
  const [text, setText] = useState("");
  const [timestamp, setTimestamp] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const notify = useToast();
  const [translations, setTranslations] = useState<Artifact[]>([]);
  const [translationError, setTranslationError] = useState("");
  const [translationRetry, setTranslationRetry] = useState(0);
  const [selectedTranslations, setSelectedTranslations] = useState<Record<string, string>>({});
  const [translationTarget, setTranslationTarget] = useState<{ message: Message } | null>(null);
  const [reviewTarget, setReviewTarget] = useState<{ id: string } | null>(null);
  const [uploadTarget, setUploadTarget] = useState<{ message: Message | null } | null>(null);
  const [deleting, setDeleting] = useState<DeletionSelection | null>(null);
  const [deletePicker, setDeletePicker] = useState(false);
  const [deletionEpoch, setDeletionEpoch] = useState(0);
  const [contextEpoch, setContextEpoch] = useState(0);
  const timelineRef = useRef<HTMLOListElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const scrollToLatest = useRef(true);
  const initialTarget = useRef(focusMessageId);

  useEffect(() => {
    if (query === search) return;
    const timer = window.setTimeout(() => {
      setPageRequest({ offset: 0 });
      setSearch(query);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [query, search]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api<Participant>(`/participants/${encodeURIComponent(id)}`).then((record) => {
      if (active) setParticipant(record);
    }).catch((err: unknown) => {
      if (active) onError(err, setError);
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id, refresh, onError]);

  useEffect(() => {
    let active = true;
    setPageLoading(true);
    setPageError("");
    const params = new URLSearchParams({ limit: "30" });
    if (search) params.set("q", search);
    if (pageRequest.latest) params.set("latest", "true");
    if (pageRequest.focusId) params.set("focus_id", pageRequest.focusId);
    if (pageRequest.offset !== undefined) params.set("offset", String(pageRequest.offset));
    api<TimelinePage>(`/participants/${encodeURIComponent(id)}/timeline?${params}`)
      .then((result) => { if (active) setPage(result); })
      .catch((err: unknown) => { if (active) onError(err, setPageError); })
      .finally(() => { if (active) setPageLoading(false); });
    return () => { active = false; };
  }, [id, pageRequest, pageRefresh, search, onError]);

  useEffect(() => {
    if (view !== "conversation") return;
    let active = true;
    setTranslationError("");
    setTranslations([]);
    api<Artifact[]>(`/participants/${encodeURIComponent(id)}/translations`)
      .then((items) => { if (active) setTranslations(items); })
      .catch((err: unknown) => {
        if (active) { setTranslations([]); onError(err, setTranslationError); }
      });
    return () => { active = false; };
  }, [id, view, translationRetry, onError]);

  useEffect(() => {
    if (!loading && !pageLoading && scrollToLatest.current && timelineRef.current) {
      const target = initialTarget.current
        ? timelineRef.current.querySelector(`[data-message-id="${CSS.escape(initialTarget.current)}"]`)
        : null;
      if (target) target.scrollIntoView({ block: "nearest" });
      else timelineRef.current.scrollTop = timelineRef.current.scrollHeight;
      initialTarget.current = null;
      scrollToLatest.current = false;
    }
  }, [loading, pageLoading, page]);

  /** Save a nonblank original message and return to the latest timeline page. */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaveError("");
    if (!text.trim()) {
      setSaveError("Enter an original message before saving.");
      return;
    }
    setSaving(true);
    try {
      await api<Message>(`/participants/${encodeURIComponent(id)}/messages`, {
        method: "POST",
        body: JSON.stringify({ sender, original_text: text, source_timestamp: timestamp || null }),
      }, session.csrf_token);
      scrollToLatest.current = true;
      setPageRequest({ latest: true });
      setText("");
      setTimestamp("");
      notify("Original message saved.");
    } catch (err) {
      onError(err, setSaveError);
    } finally {
      setSaving(false);
    }
  }

  /** Open the timeline page containing the requested message. */
  function openMessage(messageId: string) {
    setQuery("");
    setSearch("");
    initialTarget.current = messageId;
    scrollToLatest.current = true;
    setPageRequest({ focusId: messageId });
    setView("conversation");
  }

  /** Refresh dependent views after conversation records are removed. */
  function recordsChanged() {
    setDeletionEpoch((n) => n + 1);
    setTranslationTarget(null);
    setReviewTarget(null);
    setTranslationRetry((n) => n + 1);
    setPageRefresh((n) => n + 1);
    setPageRequest({ latest: true });
  }

  if (loading) return <section className="panel"><p role="status">Loading conversation…</p></section>;
  if (error) return <section className="panel"><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" onClick={() => setRefresh((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></section>;
  if (!participant) return null;

  return (
    <>
      <header className="live-conversation-header" aria-labelledby="conversation-heading">
        <span className="workspace-avatar" aria-hidden="true">{participantName(participant).slice(0, 1).toLocaleUpperCase()}</span>
        <div className="live-header-name"><h2 id="conversation-heading">{participantName(participant)}</h2><p>{participant.preferred_language === "fr" ? "French" : "English"} · Consent: {consentLabel(participant.consent_status)}</p></div>
        {view !== "notes" && view !== "workflow" && view !== "media" && <button type="button" className="workspace-icon-button context-toggle" aria-label={contextOpen ? "Hide participant context" : "Show participant context"} aria-pressed={contextOpen} onClick={() => setContextOpen((open) => !open)}>{contextOpen ? <PanelRightClose aria-hidden="true" /> : <PanelRightOpen aria-hidden="true" />}</button>}
      </header>
      {participant.consent_status === "withdrawn" && <p className="warning live-consent-warning">Consent is withdrawn. Existing records are retained; withdrawal is not deletion.</p>}
      <nav className="live-tabs" aria-label="Participant views">
        {([["conversation", "Conversation", MessageSquare], ["notes", "Notes & tags", NotebookPen], ["workflow", "Translate & draft", Languages], ["media", "Media library", Images], ["participant", "Details", UserRound]] as const).map(([key, label, Icon]) => (
          <button type="button" key={key} className={view === key ? "active" : ""} aria-current={view === key ? "page" : undefined} onClick={() => setView(key)}><Icon aria-hidden="true" />{label}</button>
        ))}
      </nav>
      <div className="live-conversation-body">
      <div className="live-view-container">
      <div className="live-chat-view" hidden={view !== "conversation"}>
        <div className={`conversation-layout${composerVisible ? "" : " composer-hidden"}`}>
          <section className="conversation-panel" aria-labelledby="messages-heading">
            <div className="section-heading">
              <div className="conversation-title">
                <h2 id="messages-heading">Original messages</h2>
                <details className="conversation-info">
                  <summary aria-label="About original messages" aria-describedby="conversation-info-text"><Info aria-hidden="true" /><span id="conversation-info-text" role="tooltip">Source text is preserved as entered. No messages are sent from this workspace.</span></summary>
                </details>
              </div>
              <div className="message-controls"><span className="count">{page?.total ?? "…"}</span>
                <button type="button" className="button-secondary" aria-expanded={composerVisible} aria-controls="message-composer" onClick={() => setComposerVisible((visible) => !visible)}>{composerVisible ? <PanelRightClose aria-hidden="true" /> : <PanelRightOpen aria-hidden="true" />}{composerVisible ? "Hide message panel" : "Show message panel"}</button>
              </div>
            </div>
            <div className="conversation-search">
              <input id="conversation-search" type="search" placeholder="Search original messages ..." maxLength={200} value={query} onChange={(event) => setQuery(event.target.value)} />
              <ActionMenu label="Chat actions">
                <button type="button" className="button-secondary" onClick={() => { if (canDelete()) setDeletePicker(true); }}><Trash2 aria-hidden="true" />Select messages to delete</button>
                <button type="button" className="button-danger" onClick={() => { if (canDelete()) setDeleting({ kind: "chat" }); }}><Trash2 aria-hidden="true" />Clear full chat</button>
              </ActionMenu>
            </div>
            {translationError && <div><p className="error" role="alert">Could not load approved translations: {translationError}</p><button type="button" className="button-secondary" onClick={() => setTranslationRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry translations</button></div>}
            {pageError && <div><p className="error" role="alert">{pageError}</p><button type="button" className="button-secondary" onClick={() => setPageRefresh((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry messages</button></div>}
            {pageLoading ? <p role="status">Loading messages…</p> : pageError ? null : !page || page.total === 0 ? <p className="empty-message">{search ? "No matching messages." : "No original messages or media yet."}</p> : (
              <>
              <p className="metadata" role="status">Showing {page.offset + 1}–{page.offset + page.items.length} of {page.total}</p>
              <ol className="message-list conversation-timeline" ref={timelineRef} tabIndex={0} aria-label="Conversation history">
                {page.items.map((item, index) => {
                  if (item.kind === "media") return <li className="message participant" key={item.media.id}><strong>Original media</strong><MediaViewer item={item.media} /></li>;
                  if (item.kind === "final_review") return <li className="message researcher final-review-entry" key={item.review.id}>
                    <strong><FileCheck aria-hidden="true" />Linked final review</strong>
                    <p className="original-text">{item.review.french_text}</p>
                    <p className="message-meta">Attached {displayDate(item.review.attached_at)} · Not an original message or a manual-send record.</p>
                    <button type="button" className="button-secondary" onClick={() => { setReviewTarget({ id: item.review.id }); setView("workflow"); }}>Open final review</button>
                  </li>;
                  const message = item.message;
                  const approved = translations.filter((item) => item.kind === "translation" && item.source.type === "message" && item.source.message?.id === message.id && item.versions.at(-1)?.status === "approved");
                  const selected = approved.find((item) => item.versions.at(-1)?.id === selectedTranslations[message.id]);
                  const version = selected?.versions.at(-1);
                  return (
                    <li className={`message ${message.sender}`} key={message.id} data-message-id={message.id}>
                      <div className="message-heading">
                        <strong>{message.sender === "participant" ? `${participantName(participant)} - Original` : message.sender === "researcher" ? "Researcher" : "System entry"}</strong>
                        <span>{message.source_timestamp !== null ? `Source: ${message.entry_method === "whatsapp_import" ? message.source_timestamp : displayDate(message.source_timestamp)}` : "Source time not provided"}</span>
                        {message.sender !== "system" && <ActionMenu label={`Actions for message ${page.offset + index + 1}`}>
                          <button type="button" className="button-secondary" onClick={() => setUploadTarget({ message })}><FileUp aria-hidden="true" />Attach media</button>
                          <button type="button" className="button-secondary" onClick={() => { setTranslationTarget({ message }); setView("workflow"); }}><Languages aria-hidden="true" />Translate message</button>
                          {approved.length > 0 && <button type="button" className="button-secondary" aria-label={`${version ? "Show original" : "Show translation"} for message ${page.offset + index + 1}`} onClick={() => setSelectedTranslations((current) => ({ ...current, [message.id]: version ? "" : approved[0].versions[approved[0].versions.length - 1].id }))}>{version ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}{version ? "Show original" : "Show translation"}</button>}
                          {version && approved.length > 1 && <label>Approved translation
                            <select value={version.id} onChange={(event) => setSelectedTranslations((current) => ({ ...current, [message.id]: event.target.value }))}>
                              {approved.map((item) => {
                                const current = item.versions[item.versions.length - 1];
                                return <option key={item.id} value={current.id}>{item.source.source_language} → {item.source.target_language} · {item.provider} · version {current.version} · {displayDate(current.created_at)} · {item.id}</option>;
                              })}
                            </select>
                          </label>}
                          <button type="button" className="button-danger" onClick={() => { if (canDelete()) setDeleting({ kind: "messages", message_ids: [message.id] }); }}><Trash2 aria-hidden="true" />Delete message</button>
                        </ActionMenu>}
                      </div>
                      {version && selected && <p className="metadata">Approved translation · {selected.source.source_language} → {selected.source.target_language} · {selected.provider} · version {version.version}</p>}
                      <p className="original-text">{version ? version.text : message.original_text}</p>
                      {item.media.map((attachment) => <MediaViewer key={attachment.id} item={attachment} />)}
                      <p className="message-meta">Entry: {message.entry_method}{message.created_at ? ` · Added ${displayDate(message.created_at)}` : ""}</p>
                    </li>
                  );
                })}
              </ol>
              <div className="pagination">
                <button type="button" className="button-secondary" disabled={page.offset === 0} onClick={() => setPageRequest({ offset: Math.max(0, page.offset - page.limit) })}><ChevronLeft aria-hidden="true" />Previous messages</button>
                <button type="button" className="button-secondary" disabled={page.offset + page.items.length >= page.total} onClick={() => setPageRequest({ offset: page.offset + page.limit })}><ChevronRight aria-hidden="true" />Next messages</button>
                <button type="button" className="button-secondary" onClick={() => { scrollToLatest.current = true; setPageRequest({ latest: true }); }}><ArrowDownToLine aria-hidden="true" />Jump to latest</button>
              </div>
              </>
            )}
          </section>
          <section id="message-composer" className="conversation-composer" aria-labelledby="message-form-heading" hidden={!composerVisible}>
            <h2 id="message-form-heading">Add an original message</h2>
            <p>Enter or paste the original text exactly as received or written.</p>
            {saveError && <p className="error" role="alert">{saveError}</p>}
            <form className="form-stack" onSubmit={submit}>
              <label htmlFor="sender">Sender</label>
              <select id="sender" value={sender} onChange={(event) => setSender(event.target.value)}><option value="participant">Participant</option><option value="researcher">Researcher</option></select>
              <label htmlFor="original-text">Original text</label>
              <textarea id="original-text" required maxLength={100000} rows={6} value={text} onChange={(event) => setText(event.target.value)} />
              <label htmlFor="timestamp">Source date and time <span className="optional">(optional, local time)</span></label>
              <input id="timestamp" type="datetime-local" value={timestamp} onChange={(event) => setTimestamp(event.target.value)} />
              <div className="form-actions"><button type="submit" disabled={saving}><Save aria-hidden="true" />{saving ? "Saving…" : "Save original message"}</button></div>
            </form>
            <div className="import-action"><button type="button" className="button-secondary" onClick={() => dialogRef.current?.showModal()}><FileUp aria-hidden="true" />Import WhatsApp .txt</button></div>
            <div className="import-action"><button type="button" className="button-secondary" onClick={() => setUploadTarget({ message: null })}><FileUp aria-hidden="true" />Add original media</button></div>
          </section>
        </div>
      </div>
      <div className="live-detail-view" hidden={view !== "participant"}>
        <ParticipantDetails participant={participant} session={session} onError={onError} onSaved={(updated) => { setParticipant(updated); onParticipantUpdated(updated); }} canDelete={canDelete} onDeleted={onDeleted} />
      </div>
      <div className="live-detail-view live-notes-view" hidden={view !== "notes"}>
        <ResearchNotes key={deletionEpoch} participantId={id} participantName={participantName(participant)} session={session} onError={onError} onChanged={() => setContextEpoch((n) => n + 1)} />
      </div>
      <div className="live-detail-view live-workflow-view" hidden={view !== "workflow"}>
        <Workflow key={deletionEpoch} participantId={id} consent={participant.consent_status} csrf={session.csrf_token} request={api} onError={onError} translationTarget={translationTarget} reviewTarget={reviewTarget} onOpenProviderSettings={onOpenProviderSettings} onConversationChanged={() => {
          setQuery(""); setSearch(""); setPageRequest({ latest: true }); setPageRefresh((n) => n + 1); scrollToLatest.current = true;
        }} />
      </div>
      {view === "media" && <div className="live-detail-view live-media-view"><MediaRepository participant={participant} session={session} onError={onError}
        onChanged={() => setPageRefresh((n) => n + 1)} onOpenMessage={openMessage} /></div>}
      </div>
      {contextOpen && view !== "notes" && view !== "workflow" && view !== "media" && <ParticipantContext participant={participant} refreshKey={`${view}:${deletionEpoch}:${contextEpoch}`} onError={onError} onView={setView} />}
      </div>
      <dialog ref={dialogRef} className="import-modal" aria-labelledby="whatsapp-import-heading" onKeyDown={(event) => {
        if (event.key === "Escape") { event.preventDefault(); dialogRef.current?.close(); }
      }}>
        <div className="modal-actions"><button type="button" className="button-secondary" onClick={() => dialogRef.current?.close()}><X aria-hidden="true" />Close import</button></div>
        <WhatsAppImportReview key={deletionEpoch} participantId={id} session={session} onError={onError} onDirtyChange={onImportDirtyChange} onConfirmed={async () => {
          const originals = await api<TimelinePage>(`/participants/${encodeURIComponent(id)}/timeline?limit=30&latest=true`);
          scrollToLatest.current = true;
          setQuery("");
          setSearch("");
          setPage(originals);
          setPageRequest({ latest: true });
        }} />
      </dialog>
      {uploadTarget && <MediaUpload participantId={id} session={session} initialMessage={uploadTarget.message} onError={onError}
        onClose={() => setUploadTarget(null)} onUploaded={(message) => {
          setUploadTarget(null);
          scrollToLatest.current = true;
          if (message) {
            openMessage(message.id);
          } else {
            setQuery("");
            setSearch("");
            setPageRequest({ latest: true });
          }
          setPageRefresh((n) => n + 1);
        }} />}
      {deletePicker && <MessagePicker participantId={id} title="Choose messages to delete" multiple includeSystem selected={[]}
        onError={onError} onCancel={() => setDeletePicker(false)} onApply={(messages) => {
          setDeletePicker(false);
          if (messages.length) setDeleting({ kind: "messages", message_ids: messages.map((message) => message.id) });
        }} />}
      {deleting && <DeleteConversationRecords participant={participant} session={session} selection={deleting}
        onError={onError} onClose={() => setDeleting(null)} onDeleted={() => {
          setDeleting(null);
          recordsChanged();
          notify("Selected records permanently deleted.");
        }} />}
    </>
  );
}
