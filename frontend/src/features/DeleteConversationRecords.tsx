import { useEffect, useRef, useState } from "react";
import { RefreshCw, Trash2, X } from "lucide-react";
import { api } from "../api";
import type { Participant, Session } from "../types";

export type DeletionSelection =
  | { kind: "messages"; message_ids: string[] }
  | { kind: "chat" }
  | { kind: "media"; media_id: string };

type Preview = { checksum: string; messages: number; media: number; notes: number; artifacts: number; reviews: number; sources: number };

/** Preview and confirm deletion of selected conversation records. */
export default function DeleteConversationRecords({ participant, session, selection, onError, onClose, onDeleted }: {
  participant: Participant;
  session: Session;
  selection: DeletionSelection;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const expected = participant.pseudonym || participant.id;
  const selectionKey = JSON.stringify(selection);
  const title = selection.kind === "chat" ? "Clear the full chat" : selection.kind === "media" ? "Delete original media" : "Delete selected messages";

  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    setPreview(null);
    api<Preview>(`/participants/${encodeURIComponent(participant.id)}/deletions/preview`, {
      method: "POST", body: selectionKey,
    }, session.csrf_token).then((result) => { if (active) setPreview(result); })
      .catch((err: unknown) => { if (active) onError(err, setError); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [participant.id, selectionKey, session.csrf_token, onError, retry]);

  /** Close the dialog unless a deletion request is in progress. */
  function close() {
    if (busy) return;
    dialog.current?.close();
    onClose();
  }

  /** Commit the reviewed deletion using its checksum and typed confirmation. */
  async function remove() {
    if (!preview || confirmation !== expected) return;
    setBusy(true);
    setError("");
    try {
      await api(`/participants/${encodeURIComponent(participant.id)}/deletions/commit`, {
        method: "POST", body: JSON.stringify({ ...selection, confirmation, checksum: preview.checksum }),
      }, session.csrf_token);
      dialog.current?.close();
      onDeleted();
    } catch (err) {
      setPreview(null);
      setConfirmation("");
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="import-modal delete-modal" aria-labelledby="delete-records-heading"
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <h2 id="delete-records-heading">{title}</h2>
    <p className="warning">This permanently removes the records below and cannot be undone. Existing backups, exports, provider copies and storage snapshots are not removed.</p>
    {selection.kind === "chat" && <p>Clearing includes unlinked media and all WhatsApp imports, including unfinished imports.</p>}
    {selection.kind === "messages" && <p>Attached media and linked notes and generated work are removed. Affected original WhatsApp source files are removed, while other parsed messages remain.</p>}
    {selection.kind !== "media" && <p>Unsaved edits in research notes and translation and drafting will be discarded when these views refresh.</p>}
    {busy && !preview && <p role="status">Checking deletion impact…</p>}
    {error && <div><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" disabled={busy} onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Review impact again</button></div>}
    {preview && <p role="status">Will remove: {preview.messages} messages, {preview.media} media files, {preview.notes} linked notes, {preview.artifacts} generated artifacts, {preview.reviews} final reviews and {preview.sources} original WhatsApp source files.</p>}
    <div className="form-stack">
      <label htmlFor="delete-records-confirmation">Type {participant.pseudonym ? "the exact participant name" : "the full participant ID"}: <strong>{expected}</strong></label>
      <input id="delete-records-confirmation" autoComplete="off" disabled={busy} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} />
    </div>
    <div className="form-actions">
      <button type="button" className="button-danger" disabled={busy || !preview || confirmation !== expected} onClick={() => void remove()}><Trash2 aria-hidden="true" />Permanently delete</button>
      <button type="button" className="button-secondary" disabled={busy} onClick={close}><X aria-hidden="true" />Cancel</button>
    </div>
  </dialog>;
}
