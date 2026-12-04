import { useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, ChevronRight, RefreshCw, X } from "lucide-react";
import { api } from "../api";
import { displayDate } from "../format";
import type { Message, MessagePage } from "../types";

type Props = {
  participantId: string;
  title: string;
  multiple?: boolean;
  selected: Message[];
  onApply: (messages: Message[]) => void;
  onCancel: () => void;
  onError: (error: unknown, setter: (message: string) => void) => void;
  toastErrors?: boolean;
  includeSystem?: boolean;
};

/** Search participant originals in bounded pages; selections survive search and page changes. */
export default function MessagePicker({ participantId, title, multiple = false, selected, onApply, onCancel, onError, toastErrors = false, includeSystem = false }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [chosen, setChosen] = useState<Message[]>(selected);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<MessagePage | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    if (query === search) return;
    const timer = window.setTimeout(() => { setOffset(0); setSearch(query); }, 250);
    return () => window.clearTimeout(timer);
  }, [query, search]);
  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    const params = new URLSearchParams({ q: search, selectable: includeSystem ? "false" : "true", offset: String(offset), limit: "25" });
    api<MessagePage>(`/participants/${encodeURIComponent(participantId)}/messages/page?${params}`)
      .then((result) => { if (active) setPage(result); })
      .catch((err: unknown) => { if (active) { setPage(null); onError(err, setError); } })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [participantId, search, offset, retry, onError, includeSystem]);

  /** Close the picker and either apply the current selection or cancel it. */
  function close(apply: boolean) {
    dialog.current?.close();
    if (apply) onApply(chosen);
    else onCancel();
  }

  return (
    <dialog ref={dialog} className="import-modal message-picker" aria-labelledby="message-picker-heading"
      onCancel={(event) => { event.preventDefault(); close(false); }}
      onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); close(false); } }}>
      <h2 id="message-picker-heading">{title}</h2>
      <label htmlFor="message-picker-search">Search participant messages</label>
      <input id="message-picker-search" type="search" placeholder="Search messages ..." maxLength={200} value={query} onChange={(event) => setQuery(event.target.value)} autoFocus />
      <p className="metadata">{chosen.length} selected{multiple ? " (maximum 100)" : ""}. Selection is applied only when you confirm.</p>
      {chosen.length > 0 && <details>
        <summary>Review selected messages ({chosen.length})</summary>
        <ul className="picker-selected">{chosen.map((item) => <li key={item.id}>
          <span>{item.sender}: {item.original_text.slice(0, 150)}{item.original_text.length > 150 ? "…" : ""}</span>
          <button type="button" className="button-secondary" onClick={() => setChosen((current) => current.filter((entry) => entry.id !== item.id))}><X aria-hidden="true" />Remove</button>
        </li>)}</ul>
      </details>}
      {error && <div>{!toastErrors && <p className="error" role="alert">{error}</p>}<button type="button" className="button-secondary" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry</button></div>}
      {busy ? <p role="status">Loading messages…</p> : page && (
        <>
          <p role="status">{page.total === 0 ? "No matching messages." : `Showing ${page.offset + 1}–${page.offset + page.items.length} of ${page.total}`}</p>
          <div className="picker-results">
            {page.items.map((message) => {
              const checked = chosen.some((item) => item.id === message.id);
              return <label className="picker-message" key={message.id}>
                <input type={multiple ? "checkbox" : "radio"} name={multiple ? undefined : "picker-message"} checked={checked}
                  disabled={multiple && !checked && chosen.length >= 100}
                  onChange={() => setChosen((current) => multiple ? (checked ? current.filter((item) => item.id !== message.id) : [...current, message]) : [message])} />
                <span><strong>{message.sender}</strong> · {message.source_timestamp ?? displayDate(message.created_at)}
                  <span className="picker-preview">{message.original_text.slice(0, 250)}{message.original_text.length > 250 ? "…" : ""}</span>
                </span>
              </label>;
            })}
          </div>
          <div className="pagination">
            <button type="button" className="button-secondary" disabled={page.offset === 0} onClick={() => setOffset(Math.max(0, page.offset - page.limit))}><ChevronLeft aria-hidden="true" />Previous</button>
            <button type="button" className="button-secondary" disabled={page.offset + page.items.length >= page.total} onClick={() => setOffset(page.offset + page.limit)}><ChevronRight aria-hidden="true" />Next</button>
          </div>
        </>
      )}
      <div className="form-actions">
        <button type="button" onClick={() => close(true)}><Check aria-hidden="true" />Use selection</button>
        <button type="button" className="button-secondary" onClick={() => close(false)}><X aria-hidden="true" />Cancel</button>
      </div>
    </dialog>
  );
}
