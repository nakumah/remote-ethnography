import { useState } from "react";
import { Download, Eye } from "lucide-react";
import { api, apiResponse } from "../api";
import { participantName, consentLabel } from "../format";
import type { Participant, Session } from "../types";
import { useToast } from "../Toast";

type ExportPreview = {
  format: "txt" | "docx" | "pdf";
  documents: { participant_id: string; text: string }[];
  originals: { path: string; sha256: string; size: number }[];
  checksum: string;
};

/** Preview and download an unencrypted export of selected participant records. */
export default function WorkspaceExport({ participants, session, onError }: {
  participants: Participant[];
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [format, setFormat] = useState<ExportPreview["format"]>("txt");
  const [preview, setPreview] = useState<ExportPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const notify = useToast();

  /** Validate participant selection and request an export preview. */
  async function createPreview() {
    if (!selected.length || selected.length > 50) {
      setError("Select between 1 and 50 participants.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api<ExportPreview>("/exports/preview", {
        method: "POST",
        body: JSON.stringify({ participant_ids: selected, format }),
      }, session.csrf_token);
      setPreview(result);
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  /** Confirm and save the previewed export, using streaming where available. */
  async function download() {
    if (!preview || !window.confirm("Download this unencrypted export containing participant data and original files?")) return;
    setBusy(true);
    setError("");
    try {
      const handle = window.showSaveFilePicker ? await window.showSaveFilePicker({
        suggestedName: "research-export.zip",
        types: [{ description: "ZIP archive", accept: { "application/zip": [".zip"] } }],
      }) : null;
      const response = await apiResponse("/exports", {
        method: "POST",
        body: JSON.stringify({ participant_ids: selected, format, checksum: preview.checksum, confirmed: true }),
      }, session.csrf_token);
      if (handle) {
        if (!response.body) throw new Error("The browser cannot stream this export.");
        await response.body.pipeTo(await handle.createWritable());
        notify("Export saved. Store the unencrypted file securely.");
      } else {
        const objectUrl = URL.createObjectURL(await response.blob());
        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = "research-export.zip";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
        notify("Download requested. Store the unencrypted export securely.");
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") setError("Export save canceled.");
      else onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="export-heading">
      <h2 id="export-heading">Export participant records</h2>
      <p className="warning">Exports are unencrypted and may contain identifiable information. Store and share them securely. Existing exports are not removed when workspace records are deleted.</p>
      <p>Each selected participant gets one document. Originals, study context, notes, tags, approved generated versions, and final sent responses are included. Unapproved and rejected versions and unsent final reviews are excluded.</p>
      <p>Original WhatsApp text and media files are included unchanged. Supported small JPEG and PNG images are embedded in Word and PDF where possible.</p>
      <p>On browsers without a save-file picker, the download may use substantial memory for large exports.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <fieldset className="workflow-message-selection">
        <legend>Participants (up to 50)</legend>
        {participants.map((participant) => <label key={participant.id}>
          <input type="checkbox" checked={selected.includes(participant.id)} disabled={busy} onChange={(event) => {
            const checked = event.target.checked;
            setSelected((current) => checked ? [...current, participant.id] : current.filter((id) => id !== participant.id));
            setPreview(null);
          }} /> {participantName(participant)} · {consentLabel(participant.consent_status)}
        </label>)}
        {participants.length === 0 && <p>No participants available.</p>}
      </fieldset>
      <div className="form-stack">
        <label htmlFor="export-format">Document format</label>
        <select id="export-format" value={format} disabled={busy} onChange={(event) => {
          const value = event.target.value;
          if (value === "txt" || value === "docx" || value === "pdf") setFormat(value);
          setPreview(null);
        }}>
          <option value="txt">Plain text</option><option value="docx">Word (.docx)</option><option value="pdf">PDF</option>
        </select>
        <button type="button" disabled={busy} onClick={() => void createPreview()}><Eye aria-hidden="true" />{busy ? "Working…" : "Preview export"}</button>
      </div>
      {preview && (
        <div className="export-preview">
          <h3>Export preview</h3>
          <p>Review the document text and companion file list before downloading. If workspace data changes, preview again.</p>
          {preview.documents.map((item) => {
            const participant = participants.find((record) => record.id === item.participant_id);
            return <details key={item.participant_id}>
              <summary>{participant ? participantName(participant) : item.participant_id}</summary>
              <pre className="export-text">{item.text}</pre>
            </details>;
          })}
          <h4>Original companion files ({preview.originals.length})</h4>
          {preview.originals.length ? <ul>{preview.originals.map((item) => <li key={item.path}>{item.path} · {item.size} bytes · SHA-256 {item.sha256}</li>)}</ul> : <p>No imported source files.</p>}
          <button type="button" disabled={busy} onClick={() => void download()}><Download aria-hidden="true" />Download ZIP</button>
        </div>
      )}
    </section>
  );
}
