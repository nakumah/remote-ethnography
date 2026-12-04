import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Copy, ExternalLink, RefreshCw, Search, X } from "lucide-react";
import type { FormEvent } from "react";
import { api } from "../api";
import { displayDate, participantName } from "../format";
import type { Participant, SearchResult } from "../types";
import { useToast } from "../Toast";
import "./workspace-search.css";

type SearchPage = { results: SearchResult[]; has_more: boolean; offset: number; limit: number };
const PAGE_SIZE = 20;

/** Search participant-owned records and inspect the complete selected result. */
export default function WorkspaceSearch({ participants, onError, onOpen }: {
  participants: Participant[];
  onError: (error: unknown, setter: (message: string) => void) => void;
  onOpen: (result: SearchResult) => void;
}) {
  const [query, setQuery] = useState("");
  const [participantId, setParticipantId] = useState("");
  const [consentStatus, setConsentStatus] = useState("");
  const [tag, setTag] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState<SearchPage | null>(null);
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [requestedOffset, setRequestedOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<SearchResult | null>(null);
  const [detail, setDetail] = useState<string | null>(null);
  const [detailBusy, setDetailBusy] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [detailRetry, setDetailRetry] = useState(0);
  const requestId = useRef(0);
  const selectedButton = useRef<HTMLButtonElement | null>(null);
  const closeDetailButton = useRef<HTMLButtonElement | null>(null);
  const notify = useToast();

  useEffect(() => () => { requestId.current += 1; }, []);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    setDetail(null);
    setDetailError("");
    setDetailBusy(true);
    const params = new URLSearchParams({
      participant_id: selected.participant_id, record_id: selected.record_id, kind: selected.kind,
    });
    api<{ content: string }>(`/search/detail?${params}`)
      .then((result) => { if (active) setDetail(result.content); })
      .catch((err: unknown) => { if (active) onError(err, setDetailError); })
      .finally(() => { if (active) setDetailBusy(false); });
    return () => { active = false; };
  }, [selected, onError, detailRetry]);

  useEffect(() => {
    if (selected && window.matchMedia("(max-width: 1100px)").matches) closeDetailButton.current?.focus();
  }, [selected]);

  /** Fetch a page for the submitted filters, ignoring superseded requests. */
  async function load(search: string, offset: number) {
    const current = ++requestId.current;
    setSelected(null);
    setRequestedOffset(offset);
    setBusy(true);
    setError("");
    const params = new URLSearchParams(search);
    params.set("offset", String(offset));
    params.set("limit", String(PAGE_SIZE));
    try {
      const found = await api<SearchPage>(`/search?${params}`);
      if (current === requestId.current) setPage(found);
    } catch (err) {
      if (current === requestId.current) {
        setPage(null);
        onError(err, setError);
      }
    } finally {
      if (current === requestId.current) setBusy(false);
    }
  }

  /** Submit the current query and filters starting from the first page. */
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = new URLSearchParams({ q: query });
    if (participantId) params.set("participant_id", participantId);
    if (consentStatus) params.set("consent_status", consentStatus);
    if (tag.trim()) params.set("tag", tag.trim());
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    const search = params.toString();
    setSubmitted(search);
    setPage(null);
    void load(search, 0);
  }

  /** Reset the form and results and invalidate any pending page request. */
  function clearSearch() {
    requestId.current += 1;
    setQuery("");
    setParticipantId("");
    setConsentStatus("");
    setTag("");
    setDateFrom("");
    setDateTo("");
    setSubmitted(null);
    setRequestedOffset(0);
    setPage(null);
    setSelected(null);
    setError("");
    setBusy(false);
  }

  /** Copy the selected full text and report clipboard failures to the user. */
  async function copyDetail() {
    if (detail === null) return;
    try {
      await navigator.clipboard.writeText(detail);
      notify("Full text copied.");
    } catch (err) {
      onError(err, (message) => notify(`Could not copy text: ${message}`, "error"));
    }
  }

  const filtersActive = Boolean(participantId || consentStatus || tag.trim() || dateFrom || dateTo);
  return <section className="workspace-search" aria-labelledby="search-heading">
    <header className="workspace-search-header">
      <h2 id="search-heading">Search the workspace</h2>
      <form onSubmit={submit}>
        <div className="workspace-search-primary">
          <div className="workspace-search-query">
            <label htmlFor="search-query">Search text</label>
            <input id="search-query" type="search" required maxLength={200} value={query} onChange={(event) => setQuery(event.target.value)} />
          </div>
          <button type="submit" disabled={busy}><Search aria-hidden="true" />{busy ? "Searching…" : "Search"}</button>
          <button type="button" className="button-secondary" onClick={clearSearch}><X aria-hidden="true" />Clear search</button>
        </div>
        <details className="workspace-search-filters">
          <summary>Search filters{filtersActive ? " (active)" : ""}</summary>
          <div className="workspace-search-filter-fields">
            <div><label htmlFor="search-participant">Participant</label>
              <select id="search-participant" value={participantId} onChange={(event) => setParticipantId(event.target.value)}>
                <option value="">All participants</option>
                {participants.map((participant) => <option value={participant.id} key={participant.id}>{participantName(participant)}</option>)}
              </select></div>
            <div><label htmlFor="search-consent">Consent status</label>
              <select id="search-consent" value={consentStatus} onChange={(event) => setConsentStatus(event.target.value)}>
                <option value="">Any status</option><option value="unknown">Unknown</option><option value="obtained">Obtained</option><option value="not_obtained">Not obtained</option><option value="withdrawn">Withdrawn</option>
              </select></div>
            <div><label htmlFor="search-tag">Participant tag (exact)</label>
              <input id="search-tag" maxLength={120} value={tag} onChange={(event) => setTag(event.target.value)} /></div>
            <div><label htmlFor="search-date-from">Recorded from (UTC)</label>
              <input id="search-date-from" type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} /></div>
            <div><label htmlFor="search-date-to">Recorded through (UTC)</label>
              <input id="search-date-to" type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} /></div>
          </div>
        </details>
      </form>
    </header>
    <div className="workspace-search-body">
    <div className="workspace-search-scroll" tabIndex={0} aria-label="Search results">
      {busy ? <p role="status">Searching…</p> : error ? <div>
        <p className="error" role="alert">{error}</p>
        {submitted !== null && <button type="button" className="button-secondary" onClick={() => void load(submitted, requestedOffset)}><RefreshCw aria-hidden="true" />Retry</button>}
      </div> : page ? page.results.length ? <ol className="workspace-search-results">
        {page.results.map((result) => <li key={`${result.kind}:${result.record_id}`} className="workspace-search-card">
          <button type="button" className="workspace-search-result-button" aria-pressed={selected?.kind === result.kind && selected.record_id === result.record_id} onClick={(event) => { if (selected !== result) { selectedButton.current = event.currentTarget; setDetail(null); setDetailError(""); setDetailBusy(true); setSelected(result); } }}>
          <p className="metadata">{result.pseudonym || `Participant ${result.participant_id}`} · {result.kind}</p>
          <p className="original-text">{result.preview}</p>
          </button>
        </li>)}
      </ol> : <p role="status">No matches found.</p> : <p>Search participant names, original messages, notes, tags, translations, drafts, final reviews, and send notes.</p>}
    </div>
    {selected && <aside className="workspace-search-detail" aria-labelledby="search-detail-heading">
      <div className="workspace-search-detail-header"><div>
        <h3 id="search-detail-heading">Result details</h3>
        <p className="metadata">{selected.pseudonym || `Participant ${selected.participant_id}`} · {selected.kind}</p>
        <p className="metadata">Recorded {displayDate(selected.created_at)}</p>
      </div><button ref={closeDetailButton} type="button" className="button-secondary" aria-label="Close result details" onClick={() => { setSelected(null); selectedButton.current?.focus(); }}><X aria-hidden="true" /></button></div>
      <div className="workspace-search-detail-content" tabIndex={0}>
        {detailBusy ? <p role="status">Loading full text…</p> : detailError ? <div>
          <p className="error" role="alert">{detailError}</p>
          <button type="button" className="button-secondary" onClick={() => setDetailRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button>
        </div> : detail !== null && <p className="original-text">{detail}</p>}
      </div>
      <div className="workspace-search-detail-actions">
        {selected.kind === "final review" ? <p>Use final review to check and copy reviewed text.</p> :
          <button type="button" className="button-secondary" disabled={detailBusy || detail === null} onClick={() => void copyDetail()}><Copy aria-hidden="true" />Copy full text</button>}
        <button type="button" className="button-secondary" onClick={() => onOpen(selected)}><ExternalLink aria-hidden="true" />{selected.kind === "message" ? "Open in conversation" : "Open participant"}</button>
      </div>
    </aside>}
    </div>
    <footer className="workspace-search-footer" aria-label="Search pagination">
      <button type="button" className="button-secondary" disabled={busy || !page || page.offset === 0 || submitted === null} onClick={() => { if (page && submitted !== null) void load(submitted, Math.max(0, page.offset - page.limit)); }}><ChevronLeft aria-hidden="true" />Previous</button>
      <span role="status">{busy ? "Searching…" : error ? "Search unavailable" : page ? page.results.length ? `${page.offset + 1}–${page.offset + page.results.length}${page.has_more ? " · More available" : ""}` : "No results on this page" : "No search yet"}</span>
      <button type="button" className="button-secondary" disabled={busy || !page || !page.has_more || submitted === null} onClick={() => { if (page && submitted !== null) void load(submitted, page.offset + page.limit); }}>Next<ChevronRight aria-hidden="true" /></button>
    </footer>
  </section>;
}
