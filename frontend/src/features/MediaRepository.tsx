import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, MessageSquare, RefreshCw, Trash2 } from "lucide-react";
import { api } from "../api";
import type { MediaOriginal, Participant, Session } from "../types";
import { useToast } from "../Toast";
import { MediaViewer } from "./Media";
import DeleteConversationRecords from "./DeleteConversationRecords";
import "./media-repository.css";

type Page = { items: MediaOriginal[]; total: number; offset: number; limit: number };

/** Browse and filter a participant's paginated original media collection. */
export default function MediaRepository({ participant, session, onError, onChanged, onOpenMessage }: {
  participant: Participant;
  session: Session;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onChanged: () => void;
  onOpenMessage: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [mediaType, setMediaType] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [deleting, setDeleting] = useState<MediaOriginal | null>(null);
  const notify = useToast();
  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(query), 250);
    return () => window.clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    if (query !== search) return;
    let active = true;
    setBusy(true);
    setError("");
    const params = new URLSearchParams({ q: search, offset: String(offset), limit: "24", media_type: mediaType });
    api<Page>(`/participants/${encodeURIComponent(participant.id)}/media?${params}`)
      .then((result) => { if (active) { setPage(result); if (result.offset !== offset) setOffset(result.offset); } })
      .catch((err: unknown) => { if (active) { setPage(null); onError(err, setError); } })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [participant.id, query, search, mediaType, offset, refresh, onError]);
  const loading = busy || query !== search;
  return <section className="media-library" aria-labelledby="media-repository-heading">
    <header className="media-library-header">
      <div><p className="workspace-kicker">PARTICIPANT MEDIA</p><h2 id="media-repository-heading">Media library</h2><p>Original media, including files linked to messages.</p></div>
      <div className="media-library-filters">
        <div><label htmlFor="media-search">Search filenames</label>
          <input id="media-search" type="search" placeholder="Search filenames" maxLength={200} value={query} onChange={(event) => { setOffset(0); setQuery(event.target.value); }} /></div>
        <div><label htmlFor="media-type">File type</label>
          <select id="media-type" value={mediaType} onChange={(event) => { setOffset(0); setMediaType(event.target.value); }}>
            <option value="">All file types</option>
            <optgroup label="Categories"><option value="image">Images</option><option value="audio">Audio</option><option value="video">Video</option></optgroup>
            <optgroup label="Image formats"><option value="image/jpeg">JPEG</option><option value="image/png">PNG</option><option value="image/gif">GIF</option><option value="image/webp">WebP</option><option value="image/heic">HEIC</option><option value="image/heif">HEIF</option></optgroup>
            <optgroup label="Audio formats"><option value="audio/mpeg">MP3 audio</option><option value="audio/mp4">M4A audio</option><option value="audio/opus">Opus audio</option><option value="audio/ogg">Ogg audio</option><option value="audio/wav">WAV audio</option><option value="audio/webm">WebM audio</option><option value="audio/3gpp">3GP audio</option></optgroup>
            <optgroup label="Video formats"><option value="video/mp4">MP4 video</option><option value="video/webm">WebM video</option><option value="video/ogg">Ogg video</option><option value="video/quicktime">QuickTime video</option><option value="video/3gpp">3GP video</option></optgroup>
          </select></div>
      </div>
    </header>
    <div className="media-library-scroll" tabIndex={0} aria-label="Media results">
    {error && <div><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" onClick={() => setRefresh((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></div>}
    {loading ? <p role="status">Loading media…</p> : page && <>
      {page.total === 0 && <p role="status">No matching media.</p>}
      <div className="media-repository-list">{page.items.map((item) => <article className="workflow-card" key={item.id}>
        <MediaViewer item={item} />
        <div className="form-actions">
          {item.message_id && <button type="button" className="button-secondary" onClick={() => { if (item.message_id) onOpenMessage(item.message_id); }}><MessageSquare aria-hidden="true" />View linked message</button>}
          <button type="button" className="button-danger" onClick={() => setDeleting(item)}><Trash2 aria-hidden="true" />Delete media</button>
        </div>
      </article>)}</div>
    </>}
    </div>
    <footer className="media-library-footer" aria-label="Media pagination">
      <button type="button" className="button-secondary" disabled={loading || !page || page.offset === 0} onClick={() => setOffset(Math.max(0, offset - (page?.limit ?? 24)))}><ChevronLeft aria-hidden="true" />Previous</button>
      <span role="status">{loading ? "Loading…" : error ? "Media unavailable" : page ? (page.total ? `${page.offset + 1}–${page.offset + page.items.length} of ${page.total}` : "0 results") : ""}</span>
      <button type="button" className="button-secondary" disabled={loading || !page || page.offset + page.items.length >= page.total} onClick={() => setOffset(offset + (page?.limit ?? 24))}>Next<ChevronRight aria-hidden="true" /></button>
    </footer>
    {deleting && <DeleteConversationRecords participant={participant} session={session}
      selection={{ kind: "media", media_id: deleting.id }} onError={onError} onClose={() => setDeleting(null)}
      onDeleted={() => { setDeleting(null); setRefresh((n) => n + 1); onChanged(); notify("Original media permanently deleted."); }} />}
  </section>;
}
