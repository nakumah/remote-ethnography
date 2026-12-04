import { useEffect, useState } from "react";
import { ArrowUpRight, RefreshCw, UserRound } from "lucide-react";
import { api } from "../api";
import { consentLabel, participantName } from "../format";
import type { Participant, ParticipantTag, ResearchNote, Study } from "../types";

/** Summarize the participant's profile, latest note, tags, and study context. */
export default function ParticipantContext({ participant, refreshKey, onError, onView }: {
  participant: Participant;
  refreshKey: string;
  onError: (error: unknown, setter: (message: string) => void) => void;
  onView: (view: "notes" | "participant") => void;
}) {
  const [notes, setNotes] = useState<ResearchNote[]>([]);
  const [tags, setTags] = useState<ParticipantTag[]>([]);
  const [study, setStudy] = useState<Study | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const base = `/participants/${encodeURIComponent(participant.id)}`;
    Promise.all([api<ResearchNote[]>(`${base}/notes`), api<ParticipantTag[]>(`${base}/tags`), api<Study | null>("/study")])
      .then(([nextNotes, nextTags, nextStudy]) => {
        if (active) { setNotes(nextNotes); setTags(nextTags); setStudy(nextStudy); }
      })
      .catch((err: unknown) => { if (active) onError(err, setError); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [participant.id, refreshKey, onError, retry]);

  return <aside className="live-context" aria-labelledby="context-heading">
    <p className="workspace-kicker">AT A GLANCE</p>
    <h2 id="context-heading">Participant context</h2>
    <div className="live-context-profile">
      <span className="workspace-avatar large" aria-hidden="true">{participantName(participant).slice(0, 1).toLocaleUpperCase()}</span>
      <h3>{participantName(participant)}</h3>
      <p>{participant.preferred_language === "fr" ? "French" : "English"}</p>
      <span className="live-context-status">Consent: {consentLabel(participant.consent_status)}</span>
    </div>
    {loading ? <p role="status">Loading context…</p> : error ? <div><p className="error" role="alert">{error}</p><button type="button" className="button-secondary" onClick={() => setRetry((n) => n + 1)}><RefreshCw aria-hidden="true" />Retry context</button></div> : <>
      <div className="live-context-section"><div className="live-context-heading"><h3>Research notes</h3><button type="button" onClick={() => onView("notes")}>View all</button></div>
        <p>{notes.length ? notes[notes.length - 1].text : "No research notes yet."}</p>
        {tags.length > 0 && <ul className="tags">{tags.map((tag) => <li key={tag.id}>{tag.name}</li>)}</ul>}
      </div>
      <div className="live-context-section"><div className="live-context-heading"><h3>Study context</h3>{study && <span>REV {study.revision}</span>}</div><p>{study ? study.title : "No study configured."}</p>{study?.description && <p>{study.description}</p>}</div>
    </>}
    <button className="live-context-link" type="button" onClick={() => onView("participant")}><UserRound aria-hidden="true" />View participant details <ArrowUpRight aria-hidden="true" /></button>
  </aside>;
}
