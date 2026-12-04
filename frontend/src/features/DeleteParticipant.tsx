import { useEffect, useRef, useState } from "react";
import { Download, Trash2, X } from "lucide-react";
import { api, apiResponse } from "../api";
import type { Participant, Session } from "../types";

declare global {
  interface Window {
    showSaveFilePicker?: (options: {
      suggestedName: string;
      types: { description: string; accept: Record<string, string[]> }[];
    }) => Promise<FileSystemFileHandle>;
  }
}

/** Require a verified participant archive and explicit confirmation before deletion. */
export default function DeleteParticipant({ participant, session, onError, onClose, onDeleted }: {
  participant: Participant;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [confirmation, setConfirmation] = useState("");
  const [checksum, setChecksum] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const expected = participant.pseudonym || participant.id;
  const supported = typeof window.showSaveFilePicker === "function" && !!window.crypto?.subtle;

  useEffect(() => { dialog.current?.showModal(); }, []);

  /** Close the dialog when no operation is in progress. */
  function close() {
    if (busy) return;
    dialog.current?.close();
    onClose();
  }

  /** Save the archive and verify each downloaded chunk against the saved file. */
  async function saveArchive() {
    setError("");
    setChecksum("");
    if (!window.showSaveFilePicker || !window.crypto?.subtle) {
      setError("This browser cannot verify a saved archive. Use a supported Chromium-based browser.");
      return;
    }
    setBusy(true);
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: `participant-${participant.id}.zip`,
        types: [{ description: "ZIP archive", accept: { "application/zip": [".zip"] } }],
      });
      const response = await apiResponse(`/participants/${encodeURIComponent(participant.id)}/deletion-archive`, { method: "POST" }, session.csrf_token);
      const snapshotChecksum = response.headers.get("X-Participant-Snapshot-SHA256");
      if (!snapshotChecksum || !/^[a-f0-9]{64}$/.test(snapshotChecksum)) throw new Error("The archive response is missing its snapshot checksum.");
      if (!response.body) throw new Error("The browser cannot stream the archive for verification.");
      const reader = response.body.getReader();
      const chunks: { length: number; digest: Uint8Array }[] = [];
      let total = 0;
      const writable = await handle.createWritable();
      try {
        while (true) {
          const result = await reader.read();
          if (result.done) break;
          for (let offset = 0; offset < result.value.length; offset += 1024 * 1024) {
            const chunk = result.value.slice(offset, offset + 1024 * 1024);
            await writable.write(chunk);
            chunks.push({ length: chunk.length, digest: new Uint8Array(await crypto.subtle.digest("SHA-256", chunk)) });
            total += chunk.length;
          }
        }
        const contentLength = response.headers.get("Content-Length");
        if (contentLength && Number(contentLength) !== total) throw new Error("The archive download was incomplete.");
        await writable.close();
      } catch (err) {
        try {
          await reader.cancel();
        } finally {
          await writable.abort();
        }
        throw err;
      } finally {
        reader.releaseLock();
      }
      const saved = await handle.getFile();
      if (saved.size !== total) {
        throw new Error("The saved archive could not be verified. Save it again before deleting.");
      }
      let position = 0;
      for (const chunk of chunks) {
        const data = await saved.slice(position, position + chunk.length).arrayBuffer();
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
        if (!chunk.digest.every((byte, index) => byte === hash[index])) {
          throw new Error("The saved archive could not be verified. Save it again before deleting.");
        }
        position += chunk.length;
      }
      setChecksum(snapshotChecksum);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") setError("Save canceled. No participant data was deleted.");
      else onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  /** Delete the participant using the saved archive's snapshot checksum. */
  async function remove() {
    if (!checksum || confirmation !== expected) return;
    setBusy(true);
    setError("");
    try {
      await api(`/participants/${encodeURIComponent(participant.id)}/delete`, {
        method: "POST",
        body: JSON.stringify({ confirmation, archive_checksum: checksum, archive_saved: true }),
      }, session.csrf_token);
      dialog.current?.close();
      onDeleted();
    } catch (err) {
      setChecksum("");
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="import-modal delete-modal" aria-labelledby="delete-participant-heading"
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <h2 id="delete-participant-heading">Permanently delete participant</h2>
    <p className="warning">This permanently removes the participant and their workspace records. It cannot be undone in the app. Existing backups and exports, including the archive saved here, remain and must be managed separately.</p>
    <p>First save a complete, unencrypted ZIP archive to your chosen location. It includes all versions and original imported files. Store it securely.</p>
    {!supported && <p className="error" role="alert">This browser cannot verify a saved archive. Use a supported Chromium-based browser to delete.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    <button type="button" className="button-secondary" disabled={busy || !supported} onClick={() => void saveArchive()}><Download aria-hidden="true" />{busy ? "Working…" : "Save complete archive"}</button>
    {checksum && <p role="status">Archive saved and verified. If participant data changes, save it again before deleting.</p>}
    <div className="form-stack">
      <label htmlFor="delete-confirmation">Type {participant.pseudonym ? "the exact participant name" : "the full participant ID"}: <strong>{expected}</strong></label>
      <input id="delete-confirmation" autoComplete="off" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} disabled={busy} />
    </div>
    <div className="form-actions">
      <button type="button" className="button-danger" disabled={busy || !checksum || confirmation !== expected} onClick={() => void remove()}><Trash2 aria-hidden="true" />Permanently delete</button>
      <button type="button" className="button-secondary" disabled={busy} onClick={close}><X aria-hidden="true" />Cancel</button>
    </div>
  </dialog>;
}
