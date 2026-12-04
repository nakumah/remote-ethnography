import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";
import type { Message, MessagePage } from "../types";
import { displayDate } from "../format";

/** Show a searchable, newest-first page of originals for workflow selection. */
export default function WorkflowMessages({ participantId, selectedId, focusMessage, request, onError, onSelect }: {
  participantId: string;
  selectedId: string | null;
  focusMessage: Message | null;
  request: <T>(path: string, options?: RequestInit, csrf?: string) => Promise<T>;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onSelect: (message: Message) => void;
}) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [pageRequest, setPageRequest] = useState<{ offset?: number; focusId?: string }>({});
  const [page, setPage] = useState<MessagePage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (focusMessage) {
      setQuery("");
      setSearch("");
      setPageRequest({ focusId: focusMessage.id });
    }
  }, [focusMessage]);
  useEffect(() => {
    if (query === search) return;
    const timer = window.setTimeout(() => { setSearch(query); setPageRequest({ offset: 0 }); }, 250);
    return () => window.clearTimeout(timer);
  }, [query, search]);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ q: search, selectable: "true", limit: "25", order: "newest" });
    if (pageRequest.focusId) params.set("focus_id", pageRequest.focusId);
    if (pageRequest.offset !== undefined) params.set("offset", String(pageRequest.offset));
    request<MessagePage>(`/participants/${encodeURIComponent(participantId)}/messages/page?${params}`)
      .then((result) => { if (active) setPage(result); })
      .catch((err: unknown) => { if (active) onError(err, setError); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [participantId, search, pageRequest, retry, request, onError]);

  return <>
    <div className="live-wf-list-heading"><p className="workspace-kicker">PARTICIPANT CONVERSATION</p><h3>Original messages</h3></div>
    <div className="live-wf-search"><Search aria-hidden="true" /><label className="visually-hidden" htmlFor="workflow-message-search">Search original messages</label><input id="workflow-message-search" type="search" maxLength={200} placeholder="Search messages" value={query} onChange={(event) => setQuery(event.target.value)} /></div>
    <div className="live-wf-list-scroll" tabIndex={0} aria-label="Original message list">
      {loading ? <p role="status">Loading messages…</p> : error ? <div><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry messages</button></div> : page && <>
        <p className="metadata" role="status">{page.total ? `${page.offset + 1}–${page.offset + page.items.length} of ${page.total}` : "No matching messages."}</p>
        <ul>{page.items.map((item) => <li key={item.id}><button type="button" className={selectedId === item.id ? "selected" : ""} aria-pressed={selectedId === item.id} onClick={() => onSelect(item)}><strong>{item.sender === "participant" ? "Participant" : "Researcher"}</strong><span className="live-wf-snippet">{item.original_text}</span><small>{displayDate(item.created_at)}</small></button></li>)}</ul>
      </>}
    </div>
    {page && !error && <div className="live-wf-list-pagination"><button type="button" className="button-secondary" aria-label="Previous original messages" disabled={loading || page.offset === 0} onClick={() => setPageRequest({ offset: Math.max(0, page.offset - page.limit) })}><ChevronLeft aria-hidden="true" /></button><span>{page.total} originals</span><button type="button" className="button-secondary" aria-label="Next original messages" disabled={loading || page.offset + page.items.length >= page.total} onClick={() => setPageRequest({ offset: page.offset + page.limit })}><ChevronRight aria-hidden="true" /></button></div>}
  </>;
}
