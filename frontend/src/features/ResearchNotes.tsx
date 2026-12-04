import { useEffect, useRef, useState } from "react";
import { Copy, Link2, MessageSquareText, NotebookPen, Plus, RefreshCw, Save, Search, Tag, Unlink, X } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import { displayDate } from "../format";
import type { Message, MessagePage, ResearchNote, ParticipantTag, Session } from "../types";
import MessagePicker from "./MessagePicker";
import { useToast } from "../Toast";
import "./research-notes.css";

/** Manage searchable participant notes, optional message links, and tags. */
export default function ResearchNotes({ participantId, participantName, session, onError, onChanged }: {
  participantId: string;
  participantName: string;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onChanged: () => void;
}) {
  const [notes, setNotes] = useState<ResearchNote[]>([]);
  const [tags, setTags] = useState<ParticipantTag[]>([]);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [pickingMessage, setPickingMessage] = useState(false);
  const [viewingMessageId, setViewingMessageId] = useState<string | null>(null);
  const [tag, setTag] = useState("");
  const [query, setQuery] = useState("");
  const [tagQuery, setTagQuery] = useState("");
  const [tagsOpen, setTagsOpen] = useState(() => window.matchMedia("(min-width: 1001px)").matches);
  const tagsToggle = useRef<HTMLButtonElement>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const base = `/participants/${encodeURIComponent(participantId)}`;
  const filteredNotes = notes.filter((item) => item.text.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())).slice().reverse();
  const filteredTags = tags.filter((item) => item.name.toLocaleLowerCase().includes(tagQuery.trim().toLocaleLowerCase()));

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    Promise.all([api<ResearchNote[]>(`${base}/notes`), api<ParticipantTag[]>(`${base}/tags`)])
      .then(([savedNotes, savedTags]) => { if (active) { setNotes(savedNotes); setTags(savedTags); } })
      .catch((err: unknown) => { if (active) onError(err, setLoadError); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [base, onError, retry]);

  /** Save a note and its optional linked message for the current participant. */
  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api<ResearchNote>(`${base}/notes`, {
        method: "POST",
        body: JSON.stringify({ text: note, message_id: message?.id ?? null }),
      }, session.csrf_token);
      setNotes((current) => [...current, saved]);
      setNote("");
      setMessage(null);
      onChanged();
      notify("Research note saved.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  /** Add a participant tag and update the displayed list. */
  async function addTag(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api<ParticipantTag>(`${base}/tags`, {
        method: "POST",
        body: JSON.stringify({ name: tag }),
      }, session.csrf_token);
      setTags((current) => [...current, saved]);
      setTag("");
      onChanged();
      notify("Tag added.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
      <section className="research-view" aria-labelledby="notes-heading">
        <header className="research-header">
          <div className="research-title"><div><p className="workspace-kicker">PARTICIPANT WORKSPACE</p><h2 id="notes-heading">Research notes</h2><p>Observations for {participantName}</p></div>
            {!loading && !loadError && <button ref={tagsToggle} type="button" className={`research-tags-toggle${tagsOpen ? " active" : ""}`} aria-expanded={tagsOpen} aria-controls={tagsOpen ? "research-tags-panel" : undefined} onClick={() => setTagsOpen((open) => !open)}><Tag aria-hidden="true" /> Participant tags <span>{tags.length}</span></button>}
          </div>
          {!loading && !loadError && <div className="research-search"><Search aria-hidden="true" /><label className="visually-hidden" htmlFor="research-note-search">Search research notes</label><input id="research-note-search" type="search" placeholder="Search research notes" value={query} onChange={(event) => setQuery(event.target.value)} />{query && <button type="button" aria-label="Clear note search" onClick={() => setQuery("")}><X aria-hidden="true" /></button>}</div>}
          {error && <p className="error" role="alert">{error}</p>}
        </header>
        {loading ? <p className="research-load" role="status">Loading notes and tags…</p> : loadError ? (
          <div className="research-load"><p className="error" role="alert">{loadError}</p><button type="button" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></div>
        ) : (
          <>
            <div className="research-body">
              <div className="research-column">
                <div className="research-list-heading"><span>RESEARCH NOTES</span><span role="status">{filteredNotes.length} of {notes.length}</span></div>
                <div className="research-timeline" tabIndex={0} aria-label="Research note history">
                  {filteredNotes.length ? <ol className="research-list">{filteredNotes.map((item) => <li key={item.id}>
                    <article className="research-entry">
                      <div className="research-entry-heading"><span><NotebookPen aria-hidden="true" /> RESEARCH NOTE</span><time dateTime={item.created_at}>{displayDate(item.created_at)}</time></div>
                      <p className="original-text">{item.text}</p>
                      {item.message_id && <button type="button" className="research-message-link" onClick={() => setViewingMessageId(item.message_id)}><MessageSquareText aria-hidden="true" /><span>Related message: {item.message_preview === null ? "Preview unavailable" : `${item.message_preview.slice(0, 150)}${item.message_preview.length > 150 ? "…" : ""}`}</span></button>}
                    </article>
                  </li>)}</ol> : <div className="research-empty"><NotebookPen aria-hidden="true" /><p>{notes.length ? "No notes match your search." : "No research notes yet."}</p>{query && <button type="button" onClick={() => setQuery("")}>Clear search</button>}</div>}
                </div>
                <form className="research-composer" onSubmit={addNote}>
                  <div className="research-composer-heading"><strong>New research note</strong><span>Notes belong to this participant.</span></div>
                  <div className="research-composer-input"><label className="visually-hidden" htmlFor="research-note">Research note</label><textarea id="research-note" required maxLength={100000} rows={2} placeholder="Write an observation…" value={note} disabled={busy} onChange={(event) => setNote(event.target.value)} /><button type="submit" disabled={busy}><Save aria-hidden="true" />Save note</button></div>
                  <div className="research-composer-footer"><button type="button" disabled={busy} onClick={() => setPickingMessage(true)}><Link2 aria-hidden="true" />{message ? "Change related message" : "Link a message"}</button>{message && <button type="button" disabled={busy} onClick={() => setMessage(null)}><Unlink aria-hidden="true" />Clear related message</button>}<span className="research-selected-message">{message ? `${message.sender}: ${message.original_text.slice(0, 150)}${message.original_text.length > 150 ? "…" : ""}` : "Optional"}</span></div>
                </form>
              </div>
              {tagsOpen && <aside id="research-tags-panel" className="research-tags-panel" aria-labelledby="research-tags-heading">
                <div className="research-tags-heading"><div><p className="workspace-kicker">PARTICIPANT CONTEXT</p><h3 id="research-tags-heading">Tags <span>{tags.length}</span></h3></div><button type="button" className="workspace-icon-button" aria-label="Close participant tags" onClick={() => { setTagsOpen(false); tagsToggle.current?.focus(); }}><X aria-hidden="true" /></button></div>
                <p>Tags belong to this participant, not individual notes.</p>
                <div className="research-search"><Search aria-hidden="true" /><label className="visually-hidden" htmlFor="research-tag-search">Search participant tags</label><input id="research-tag-search" type="search" placeholder="Search tags" value={tagQuery} onChange={(event) => setTagQuery(event.target.value)} /></div>
                <div className="research-tag-list" tabIndex={0} aria-label="Participant tag list">
                  {filteredTags.length ? <ul>{filteredTags.map((item) => <li key={item.id}><Tag aria-hidden="true" />{item.name}</li>)}</ul> : <p>{tags.length ? "No matching tags." : "No tags yet."}</p>}
                </div>
                <form className="research-tag-form" onSubmit={addTag}><label htmlFor="participant-tag">Add participant tag</label><input id="participant-tag" required maxLength={120} placeholder="Tag name" value={tag} disabled={busy} onChange={(event) => setTag(event.target.value)} /><button type="submit" disabled={busy}><Plus aria-hidden="true" />Add tag</button></form>
              </aside>}
            </div>
            {pickingMessage && <MessagePicker participantId={participantId} title="Choose related message" selected={message ? [message] : []} onError={onError} onCancel={() => setPickingMessage(false)} onApply={(chosen) => { setMessage(chosen[0] ?? null); setPickingMessage(false); }} />}
            {viewingMessageId && <NoteMessageDialog participantId={participantId} messageId={viewingMessageId} onError={onError} onClose={() => setViewingMessageId(null)} />}
          </>
        )}
      </section>
  );
}

/** Fetch and display the complete participant message linked to a note. */
function NoteMessageDialog({ participantId, messageId, onError, onClose }: {
  participantId: string;
  messageId: string;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const notify = useToast();

  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ focus_id: messageId, limit: "1", selectable: "true" });
    api<MessagePage>(`/participants/${encodeURIComponent(participantId)}/messages/page?${params}`)
      .then((page) => {
        const found = page.items.find((item) => item.id === messageId);
        if (!found) throw new Error("The linked message is unavailable.");
        if (active) setMessage(found);
      })
      .catch((err: unknown) => { if (active) onError(err, setError); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [messageId, participantId, onError, retry]);

  /** Close the linked-message dialog and notify its parent. */
  function close() {
    dialog.current?.close();
    onClose();
  }

  /** Copy message text or its identifier, reporting clipboard errors. */
  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      notify(`${label} copied.`);
    } catch (err) {
      onError(err, (detail) => notify(`Could not copy ${label.toLowerCase()}: ${detail}`, "error"));
    }
  }

  return <dialog ref={dialog} className="import-modal message-picker" aria-labelledby="note-message-heading"
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <h2 id="note-message-heading">Related message</h2>
    <p className="metadata">Message ID: {messageId}</p>
    {loading ? <p role="status">Loading message…</p> : error ? (
      <><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></>
    ) : message && <p className="original-text">{message.original_text}</p>}
    <div className="form-actions">
      <button type="button" disabled={!message || loading} onClick={() => { if (message) void copy(message.original_text, "Message"); }}><Copy aria-hidden="true" />Copy full message</button>
      <button type="button" className="button-secondary" onClick={() => void copy(messageId, "Message ID")}><Copy aria-hidden="true" />Copy message ID</button>
      <button type="button" className="button-secondary" onClick={close}><X aria-hidden="true" />Close</button>
    </div>
  </dialog>;
}
