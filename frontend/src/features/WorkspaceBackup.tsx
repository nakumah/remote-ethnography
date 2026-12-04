import { useEffect, useRef, useState } from "react";
import { Download, FolderOpen, Trash2, X } from "lucide-react";
import { api, apiResponse } from "../api";
import type { Session } from "../types";

declare global {
  interface Window {
    showDirectoryPicker?: () => Promise<FileSystemDirectoryHandle>;
  }
}

/** Stream a download to disk and verify its saved bytes chunk by chunk. */
async function saveVerified(response: Response, handle: FileSystemFileHandle) {
  if (!response.body || !crypto.subtle) throw new Error("This browser cannot verify the saved file.");
  const reader = response.body.getReader();
  const writable = await handle.createWritable();
  const chunks: { length: number; digest: Uint8Array }[] = [];
  let total = 0;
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
    const length = response.headers.get("Content-Length");
    if (!length || Number(length) !== total) throw new Error("The download was incomplete.");
    await writable.close();
  } catch (error) {
    try { await reader.cancel(); } finally { await writable.abort(); }
    throw error;
  } finally {
    reader.releaseLock();
  }
  const saved = await handle.getFile();
  if (saved.size !== total) throw new Error("The saved file could not be verified.");
  let position = 0;
  for (const chunk of chunks) {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", await saved.slice(position, position + chunk.length).arrayBuffer()));
    if (!chunk.digest.every((value, index) => value === digest[index])) throw new Error("The saved file could not be verified.");
    position += chunk.length;
  }
}

/** Encode a UTF-8 recovery secret for use in a request header. */
function encodedSecret(secret: string) {
  return btoa(Array.from(new TextEncoder().encode(secret), (byte) => String.fromCharCode(byte)).join(""));
}

/** Manage encrypted backups, isolated recovery, and guarded study deletion. */
export default function WorkspaceBackup({ session, onError, onClose, deleteStudy }: {
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onClose: () => void;
  deleteStudy?: { title: string; onDeleted: () => void };
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [passphrase, setPassphrase] = useState("");
  const [repeat, setRepeat] = useState("");
  const [recoveryKey, setRecoveryKey] = useState("");
  const [savedKey, setSavedKey] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [method, setMethod] = useState<"passphrase" | "recovery">("passphrase");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [backupChecksum, setBackupChecksum] = useState("");
  const [confirmation, setConfirmation] = useState("");

  useEffect(() => { dialog.current?.showModal(); }, []);

  /** Prevent closing while busy or before acknowledging the recovery key. */
  function close() {
    if (busy) return;
    if (recoveryKey && !savedKey) {
      setError("Save the recovery key separately and acknowledge it before closing.");
      return;
    }
    dialog.current?.close();
    onClose();
  }

  /** Create and verify an encrypted backup and present its recovery key. */
  async function create() {
    if (!window.showSaveFilePicker || !crypto.subtle) {
      setError("A supported Chromium-based browser is required to save and verify the backup.");
      return;
    }
    if (passphrase.length < 12 || passphrase !== repeat) {
      setError("Use matching passphrases of at least 12 characters.");
      return;
    }
    if (recoveryKey && !savedKey) {
      setError("Save the previous recovery key before creating another backup.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    setBackupChecksum("");
    try {
      const handle = await window.showSaveFilePicker({
        suggestedName: "workspace.rebackup",
        types: [{ description: "Encrypted workspace backup", accept: { "application/octet-stream": [".rebackup"] } }],
      });
      const response = await apiResponse("/backups", {
        method: "POST", body: JSON.stringify({ passphrase, for_study_deletion: !!deleteStudy }),
      }, session.csrf_token);
      const key = response.headers.get("X-Backup-Recovery-Key");
      if (!key || !/^[A-Za-z0-9_-]{43}$/.test(key)) throw new Error("The backup response did not contain a valid recovery key.");
      const checksum = response.headers.get("X-Study-Snapshot-SHA256");
      if (deleteStudy && (!checksum || !/^[a-f0-9]{64}$/.test(checksum))) throw new Error("The backup response did not contain a valid study snapshot.");
      await saveVerified(response, handle);
      setBackupChecksum(checksum ?? "");
      setRecoveryKey(key);
      setSavedKey(false);
      setPassphrase("");
      setRepeat("");
      setNotice("Encrypted backup saved and verified. Save its recovery key separately now.");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") setError("Backup save canceled.");
      else onError(err, setError);
    } finally { setBusy(false); }
  }

  /** Delete the study after a verified backup and exact title confirmation. */
  async function removeStudy() {
    if (!deleteStudy || !backupChecksum || !savedKey || confirmation !== deleteStudy.title) return;
    setBusy(true);
    setError("");
    try {
      await api("/backups/delete-study", {
        method: "POST",
        body: JSON.stringify({ confirmation, backup_checksum: backupChecksum, backup_saved: true }),
      }, session.csrf_token);
      dialog.current?.close();
      deleteStudy.onDeleted();
    } catch (err) {
      onError(err, setError);
    } finally { setBusy(false); }
  }

  /** Save a verified recovered database in a new directory without replacing the workspace. */
  async function restore() {
    if (!window.showDirectoryPicker || !crypto.subtle || !crypto.randomUUID) {
      setError("A supported Chromium-based browser is required for isolated restore.");
      return;
    }
    if (!file || !secret) {
      setError("Choose a backup and enter its passphrase or recovery key.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const parent = await window.showDirectoryPicker();
      const response = await apiResponse("/backups/restore", {
        method: "POST", body: file,
        headers: { "Content-Type": "application/octet-stream", "X-Backup-Method": method, "X-Backup-Secret": encodedSecret(secret) },
      }, session.csrf_token);
      const name = `recovered-workspace-${crypto.randomUUID()}`;
      try {
        await parent.getDirectoryHandle(name);
        throw new Error("The generated recovery directory already exists. Please retry.");
      } catch (err) {
        if (!(err instanceof DOMException) || err.name !== "NotFoundError") throw err;
      }
      const directory = await parent.getDirectoryHandle(name, { create: true });
      const handle = await directory.getFileHandle("research.sqlite3", { create: true });
      await saveVerified(response, handle);
      setSecret("");
      setNotice(`Verified, unencrypted database saved in ${name}. The active workspace was not changed.`);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") setError("Restore canceled. The active workspace was not changed.");
      else onError(err, setError);
    } finally { setBusy(false); }
  }

  return <dialog ref={dialog} className="import-modal delete-modal" aria-labelledby="backup-heading"
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <h2 id="backup-heading">{deleteStudy ? "Permanently delete study" : "Encrypted backup and recovery"}</h2>
    <p>Backups contain the whole workspace, including original media. Each backup uses its own passphrase and recovery key; changing the passphrase does not change older backups.</p>
    {deleteStudy && <p className="warning">This permanently deletes the study, all participants and their data from the active workspace. Unsaved study edits will be discarded. Save and verify a fresh backup and its recovery key first. Existing backups, exports, provider copies and storage snapshots remain; forensic erasure is not guaranteed.</p>}
    <p className="warning">Restore creates an unencrypted database in a new directory and can bring back previously deleted data. Temporary files and storage snapshots may retain unencrypted copies. The active workspace is never replaced.</p>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="success" role="status">{notice}</p>}
    <h3>Create backup</h3>
    <div className="form-stack">
      <label htmlFor="backup-passphrase">Backup passphrase (at least 12 characters)</label>
      <input id="backup-passphrase" type="password" autoComplete="new-password" maxLength={512} value={passphrase} disabled={busy} onChange={(event) => setPassphrase(event.target.value)} />
      <label htmlFor="backup-repeat">Repeat passphrase</label>
      <input id="backup-repeat" type="password" autoComplete="new-password" maxLength={512} value={repeat} disabled={busy} onChange={(event) => setRepeat(event.target.value)} />
      <button type="button" className="button-secondary" disabled={busy} onClick={() => void create()}><Download aria-hidden="true" />Save encrypted backup</button>
    </div>
    {recoveryKey && <div className="warning">
      <p>Save this backup's recovery key separately in your password manager. It cannot be shown again after closing.</p>
      <p><code>{recoveryKey}</code></p>
      <label><input type="checkbox" checked={savedKey} onChange={(event) => setSavedKey(event.target.checked)} />I saved this recovery key separately.</label>
    </div>}
    {deleteStudy ? <div className="form-stack">
      <h3>Confirm permanent deletion</h3>
      <p>Type the current study title exactly: <strong>{deleteStudy.title}</strong></p>
      <label htmlFor="delete-study-confirmation">Study title</label>
      <input id="delete-study-confirmation" value={confirmation} disabled={busy} onChange={(event) => setConfirmation(event.target.value)} />
      <button type="button" className="button-danger" disabled={busy || !backupChecksum || !savedKey || confirmation !== deleteStudy.title} onClick={() => void removeStudy()}><Trash2 aria-hidden="true" />Permanently delete study</button>
    </div> : <><h3>Restore to a separate directory</h3>
    <div className="form-stack">
      <label htmlFor="backup-file">Encrypted backup file</label>
      <input id="backup-file" type="file" accept=".rebackup" disabled={busy} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
      <label htmlFor="backup-method">Unlock with</label>
      <select id="backup-method" value={method} disabled={busy} onChange={(event) => setMethod(event.target.value === "recovery" ? "recovery" : "passphrase")}>
        <option value="passphrase">Backup passphrase</option><option value="recovery">Recovery key</option>
      </select>
      <label htmlFor="backup-secret">{method === "recovery" ? "Recovery key" : "Backup passphrase"}</label>
      <input id="backup-secret" type="password" autoComplete="off" maxLength={512} value={secret} disabled={busy} onChange={(event) => setSecret(event.target.value)} />
      <button type="button" className="button-secondary" disabled={busy} onClick={() => void restore()}><FolderOpen aria-hidden="true" />Choose directory and restore</button>
    </div></>}
    <div className="form-actions"><button type="button" className="button-secondary" disabled={busy} onClick={close}><X aria-hidden="true" />Close</button></div>
  </dialog>;
}
