import { useEffect, useRef, useState } from "react";
import { Expand, FileUp, Link2, X } from "lucide-react";
import type { FormEvent } from "react";
import { api, apiResponse } from "../api";
import { displayDate } from "../format";
import type { MediaOriginal, Message, Session } from "../types";
import { useToast } from "../Toast";
import MessagePicker from "./MessagePicker";

type Props = {
  participantId: string;
  session: Session;
  initialMessage: Message | null;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onClose: () => void;
  onUploaded: (message: Message | null) => void;
};

const typesByExtension: Record<string, string> = {
  jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", gif: "image/gif", webp: "image/webp", heic: "image/heic", heif: "image/heif",
  mp3: "audio/mpeg", m4a: "audio/mp4", ogg: "audio/ogg", opus: "audio/opus", wav: "audio/wav",
  mp4: "video/mp4", m4v: "video/mp4", webm: "video/webm", ogv: "video/ogg", mov: "video/quicktime", "3gp": "video/3gpp",
};

const typeAliases: Record<string, string> = {
  "audio/x-wav": "audio/wav", "audio/wave": "audio/wav",
  "audio/x-m4a": "audio/mp4", "video/x-m4v": "video/mp4",
};

/** Upload an original media file, optionally linking it to a participant message. */
export function MediaUpload({ participantId, session, initialMessage, onError, onClose, onUploaded }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState(initialMessage);
  const [picker, setPicker] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [limit, setLimit] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const notify = useToast();

  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let active = true;
    api<{ max_bytes: number }>(`/participants/${encodeURIComponent(participantId)}/media-limit`)
      .then((result) => { if (active) setLimit(result.max_bytes); })
      .catch((err: unknown) => { if (active) onError(err, setError); });
    return () => { active = false; };
  }, [participantId, onError]);

  /** Close the dialog only when no upload is in progress. */
  function close() {
    if (busy) return;
    dialog.current?.close();
    onClose();
  }

  /** Validate and upload the selected original without starting media analysis. */
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || limit === null) return;
    if (file.size > limit) { setError("The file exceeds the configured per-file size limit."); return; }
    const detected = file.type === "application/octet-stream" ? "" : file.type;
    const type = typeAliases[detected] ?? (detected || typesByExtension[file.name.split(".").at(-1)?.toLowerCase() ?? ""]);
    if (!type) { setError("The file type is not recognized. Choose a supported image, audio, or video file."); return; }
    setBusy(true);
    setError("");
    try {
      const headers = new Headers({
        "Content-Type": "application/octet-stream",
        "X-Media-Filename": encodeURIComponent(file.name),
        "X-Media-Type": type,
      });
      if (message) headers.set("X-Media-Message-Id", message.id);
      await apiResponse(`/participants/${encodeURIComponent(participantId)}/media`, {
        method: "POST", headers, body: file,
      }, session.csrf_token);
      notify("Original media saved. No analysis was started.");
      dialog.current?.close();
      onUploaded(message);
    } catch (err) {
      onError(err, setError);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <dialog ref={dialog} className="import-modal" aria-labelledby="media-upload-heading"
      onCancel={(event) => { event.preventDefault(); close(); }}>
      <h2 id="media-upload-heading">Add original media</h2>
      <p>Attach an image, audio or video original. It is not analyzed or sent to a provider.</p>
      <p className="metadata">{limit === null ? "Loading size limit…" : `Maximum per file: ${(limit / 1024 / 1024).toFixed(1)} MiB.`}</p>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="form-stack" onSubmit={(event) => void upload(event)}>
        <label htmlFor="media-file">Media file</label>
        <input id="media-file" type="file" accept="image/jpeg,image/png,image/gif,image/webp,image/heic,image/heif,audio/mpeg,audio/mp4,audio/opus,audio/ogg,audio/wav,audio/webm,audio/3gpp,video/mp4,video/webm,video/ogg,video/quicktime,video/3gpp,.m4a,.opus,.wav,.m4v,.3gp" required disabled={busy} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        <p>{message ? `Linked to: ${message.original_text.slice(0, 150)}${message.original_text.length > 150 ? "…" : ""}` : "No message linked; this will appear at its upload time."}</p>
        <div className="form-actions">
          <button type="button" className="button-secondary" disabled={busy} onClick={() => setPicker(true)}><Link2 aria-hidden="true" />Choose message</button>
          {message && <button type="button" className="button-secondary" disabled={busy} onClick={() => setMessage(null)}><X aria-hidden="true" />Remove link</button>}
        </div>
        <div className="form-actions">
          <button type="submit" disabled={busy || !file || limit === null}><FileUp aria-hidden="true" />{busy ? "Uploading…" : "Save original media"}</button>
          <button type="button" className="button-secondary" disabled={busy} onClick={close}><X aria-hidden="true" />Cancel</button>
        </div>
      </form>
    </dialog>
    {picker && <MessagePicker participantId={participantId} title="Choose a message for this media" selected={message ? [message] : []}
      onApply={(selected) => { setMessage(selected[0] ?? null); setPicker(false); }}
      onCancel={() => setPicker(false)} onError={onError} />}
  </>;
}

/** Display an original with playback, download, provenance, and pop-out actions. */
export function MediaViewer({ item }: { item: MediaOriginal }) {
  const url = `/api/participants/${encodeURIComponent(item.participant_id)}/media/${encodeURIComponent(item.id)}`;
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState(false);
  return <div className="media-original">
    <p><strong>{item.filename}</strong> · {item.media_type} · {(item.size / 1024 / 1024).toFixed(2)} MiB</p>
    {item.media_type.startsWith("image/") ? <img src={url} alt={item.filename} loading="lazy" onError={() => setFailed(true)} /> :
      item.media_type.startsWith("audio/") ? <audio controls preload="none" src={url} onError={() => setFailed(true)}>Your browser cannot play this audio.</audio> :
      <video controls preload="none" src={url} onError={() => setFailed(true)}>Your browser cannot play this video.</video>}
    {failed && <p className="error" role="alert">This media could not be displayed or played. Check your session and browser format support, or download the original.</p>}
    {(item.media_type.startsWith("image/") || item.media_type.startsWith("video/")) &&
      <button type="button" className="button-secondary" onClick={() => setExpanded(true)}><Expand aria-hidden="true" />Pop out {item.media_type.startsWith("image/") ? "image" : "video"}</button>}
    <p><a href={url} download={item.filename}>Download original</a> · Added {displayDate(item.created_at)}</p>
    <details><summary>Original media provenance</summary><p>Media ID: {item.id}<br />SHA-256: {item.sha256}{item.message_id && <><br />Message ID: {item.message_id}</>}</p></details>
    {expanded && <MediaPopout item={item} url={url} onClose={() => setExpanded(false)} />}
  </div>;
}

/** Show an image or video original in a larger dialog. */
function MediaPopout({ item, url, onClose }: { item: MediaOriginal; url: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className="import-modal media-popout" aria-label={`View ${item.filename}`}
    onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <div className="section-heading"><h2>{item.filename}</h2><button type="button" className="button-secondary" onClick={onClose}><X aria-hidden="true" />Close</button></div>
    {item.media_type.startsWith("image/") ? <img src={url} alt={item.filename} onError={() => setFailed(true)} /> :
      <video src={url} controls onError={() => setFailed(true)}>Your browser cannot play this video.</video>}
    {failed && <p className="error" role="alert">This media could not be displayed or played. Check your session and browser format support, or download the original.</p>}
    <p><a href={url} download={item.filename}>Download original</a></p>
  </dialog>;
}
