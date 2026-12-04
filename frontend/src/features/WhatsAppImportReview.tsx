import { useEffect, useState } from "react";
import { Check, ChevronLeft, ChevronRight, Download, FileUp, RefreshCw } from "lucide-react";
import type { ChangeEvent } from "react";
import { api } from "../api";
import { formatFileSize } from "../format";
import type { WhatsAppImport, Session } from "../types";

/** Upload and review a WhatsApp text export before confirming sender mappings. */
export default function WhatsAppImportReview({ participantId, session, onError, onConfirmed, onDirtyChange }: {
  participantId: string;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onConfirmed: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState("");
  const [preview, setPreview] = useState<WhatsAppImport | null>(null);
  const [previewOffset, setPreviewOffset] = useState(0);
  const [mapping, setMapping] = useState<Record<string, "" | "participant" | "researcher">>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    onDirtyChange(Boolean(file) && preview?.status !== "confirmed");
  }, [file, preview, onDirtyChange]);

  /** Reset the prior review and validate the selected text file. */
  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const next = event.target.files?.[0] ?? null;
    setFile(next);
    setPreview(null);
    setPreviewOffset(0);
    setMapping({});
    setError("");
    setNotice("");
    if (!next) {
      setFileError("");
    } else if (!next.name.toLowerCase().endsWith(".txt")) {
      setFileError("Choose a WhatsApp .txt export.");
    } else if (next.size === 0) {
      setFileError("The selected file is empty. Choose a non-empty .txt export.");
    } else if (next.size > 10 * 1024 * 1024) {
      setFileError("The file exceeds the 10 MiB import limit.");
    } else {
      setFileError("");
    }
  }

  /** Send the selected file's original bytes and load its import preview. */
  async function upload() {
    if (!file || fileError) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      const chunkSize = 0x8000;
      for (let offset = 0; offset < bytes.length; offset += chunkSize) {
        binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
      }
      const content_base64 = btoa(binary);
      const result = await api<WhatsAppImport>("/imports/whatsapp-text", {
        method: "POST",
        body: JSON.stringify({
          participant_id: participantId,
          filename: file.name,
          content_base64,
        }),
      }, session.csrf_token);
      setPreview(result);
      setPreviewOffset(0);
      setMapping(Object.fromEntries(result.sender_labels.map((label) => [label, result.sender_mapping[label] ?? ""])));
      setNotice(result.duplicate
        ? "This exact file was already imported for this participant. The existing import is shown below; no second copy was created."
        : "File uploaded. Review every entry and sender label before confirming.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  /** Reload the saved preview while retaining unsaved mappings where possible. */
  async function reloadPreview() {
    if (!preview) return;
    setBusy(true);
    setError("");
    try {
      const saved = await api<WhatsAppImport>(`/imports/${encodeURIComponent(preview.id)}`);
      setPreview(saved);
      setPreviewOffset(0);
      setMapping((current) => Object.fromEntries(
        saved.sender_labels.map((label) => [label, saved.sender_mapping[label] ?? current[label] ?? ""]),
      ));
      setNotice("Saved import preview reloaded.");
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  /** Confirm sender mappings and refresh the conversation after import. */
  async function confirmImport() {
    if (!preview) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const confirmed = await api<WhatsAppImport>(`/imports/${encodeURIComponent(preview.id)}/confirm`, {
        method: "POST",
        body: JSON.stringify({ sender_mapping: mapping }),
      }, session.csrf_token);
      setPreview(confirmed);
      setNotice("Import confirmed.");
      try {
        await onConfirmed();
        setNotice("Import confirmed. The conversation has been refreshed.");
      } catch (refreshError) {
        onError(refreshError, setError);
        setNotice("Import confirmed, but the conversation could not be refreshed. Reopen this participant to retry.");
      }
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  const allSendersMapped = Boolean(preview)
    && preview!.sender_labels.every((label) => mapping[label] === "participant" || mapping[label] === "researcher");
  const canConfirm = Boolean(preview)
    && preview!.status === "review_required"
    && preview!.warnings.length === 0
    && allSendersMapped
    && !busy;

  return (
    <section className="panel" aria-labelledby="whatsapp-import-heading">
      <p className="eyebrow">WhatsApp text import</p>
      <h2 id="whatsapp-import-heading">Import and review a .txt export</h2>
      <p>Select a text export. The file is uploaded as its original bytes; nothing is sent from this workspace.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="success" role="status">{notice}</p>}
      <div className="form-stack">
        <label htmlFor="whatsapp-text-file">WhatsApp .txt file</label>
        <input
          id="whatsapp-text-file"
          type="file"
          accept=".txt,text/plain"
          aria-describedby="whatsapp-file-details"
          onClick={(event) => {
            if (file && preview?.status !== "confirmed" && !window.confirm("Choose another file and discard the current import review and sender mappings?")) event.preventDefault();
          }}
          onChange={chooseFile}
          disabled={busy}
        />
        <p className="file-details" id="whatsapp-file-details">
          {file ? `${file.name} · ${formatFileSize(file.size)}` : "No file selected. Maximum size: 10 MiB."}
        </p>
        {fileError && <p className="error" role="alert">{fileError}</p>}
        <div className="form-actions">
          <button type="button" disabled={!file || Boolean(fileError) || busy} onClick={() => void upload()}>
            <FileUp aria-hidden="true" />
            {busy && !preview ? "Uploading…" : "Upload and preview"}
          </button>
          {preview && <button className="button-secondary" type="button" disabled={busy} onClick={() => void reloadPreview()}><RefreshCw aria-hidden="true" />Reload saved preview</button>}
        </div>
      </div>

      {preview && (
        <div className="import-review" aria-labelledby="import-preview-heading">
          <div className="section-heading">
            <h3 id="import-preview-heading">Complete import preview</h3>
            <span className="count">{preview.entries.length} entries</span>
          </div>
          <p className="metadata">
            File: {preview.filename} · SHA-256: <code>{preview.sha256}</code> · Status: <strong>{preview.status === "confirmed" ? "Confirmed" : "Review required"}</strong>
          </p>
          {preview.source_available
            ? <p><a className="source-download" href={`/api/imports/${encodeURIComponent(preview.id)}/source`}><Download aria-hidden="true" />Download original .txt source</a></p>
            : <p className="warning">The original source file was removed after message deletion. Other parsed entries remain.</p>}
          {preview.duplicate && <p className="warning" role="status">Duplicate file: this participant already has this exact source file. Review the existing import status above.</p>}
          {preview.status === "confirmed" && <p className="success" role="status">This import has already been confirmed. It will not be added again.</p>}
          {preview.warnings.length > 0 && (
            <div className="warning" role="alert">
              <strong>Review warnings — confirmation is disabled.</strong>
              <ul>{preview.warnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}</ul>
            </div>
          )}

          <h4>Sender mapping</h4>
          {preview.sender_labels.length === 0
            ? <p>No sender labels were detected. Review the complete entry list and any warnings carefully.</p>
            : <div className="sender-mappings">
              {preview.sender_labels.map((label, index) => (
                <div className="sender-mapping" key={`${label}-${index}`}>
                  <label htmlFor={`sender-map-${index}`}>{label}</label>
                  <select
                    id={`sender-map-${index}`}
                    value={mapping[label] ?? ""}
                    disabled={preview.status === "confirmed" || busy}
                    onChange={(event) => setMapping((current) => ({
                      ...current,
                      [label]: event.target.value as "" | "participant" | "researcher",
                    }))}
                  >
                    <option value="">Choose sender role</option>
                    <option value="participant">Participant</option>
                    <option value="researcher">Researcher</option>
                  </select>
                </div>
              ))}
            </div>}
          {preview.status === "review_required" && !allSendersMapped && preview.sender_labels.length > 0 && <p className="metadata">Map every sender label before confirming.</p>}

          <h4>All entries in source order</h4>
          {preview.entries.length === 0 ? <p>No entries were returned. Check the warnings before proceeding.</p> : (
            <>
            <p className="metadata" role="status">Showing {previewOffset + 1}–{Math.min(previewOffset + 30, preview.entries.length)} of {preview.entries.length}</p>
            <ol className="import-entry-list">
              {preview.entries.slice(previewOffset, previewOffset + 30).map((entry) => (
                <li className={`import-entry ${entry.kind}`} key={entry.sequence}>
                  <div className="message-heading">
                    <strong>Entry {entry.sequence} · {entry.kind === "system" ? "System" : "Message"}{entry.sender_label ? ` · ${entry.sender_label}` : ""}</strong>
                    <span>{entry.source_timestamp !== null ? `Raw source timestamp: ${entry.source_timestamp}` : "No source timestamp"}</span>
                  </div>
                  <p className="original-text">{entry.original_text}</p>
                </li>
              ))}
            </ol>
            <div className="pagination">
              <button type="button" className="button-secondary" disabled={previewOffset === 0} onClick={() => setPreviewOffset(Math.max(0, previewOffset - 30))}><ChevronLeft aria-hidden="true" />Previous entries</button>
              <button type="button" className="button-secondary" disabled={previewOffset + 30 >= preview.entries.length} onClick={() => setPreviewOffset(previewOffset + 30)}><ChevronRight aria-hidden="true" />Next entries</button>
            </div>
            </>
          )}
          {preview.status === "review_required" && (
            <div className="form-actions">
              <button type="button" disabled={!canConfirm} onClick={() => void confirmImport()}>
                <Check aria-hidden="true" />
                {busy ? "Confirming…" : "Confirm import"}
              </button>
              {preview.warnings.length > 0 && <span className="metadata">The original is retained; import requires a supported export without these warnings.</span>}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
