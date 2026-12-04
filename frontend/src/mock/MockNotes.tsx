import { useState } from "react";
import { FileText, Link2, NotebookPen, Plus, Search, Tag, X } from "lucide-react";
import "./mock-notes.css";

const noteExamples = [
  "A short walk before work seems to create a little space at the start of the day.",
  "Follow up on what changes when the morning feels more rushed.",
  "The participant describes a familiar route as a helpful part of the routine.",
  "Notice how a shared meal provides an opportunity to reconnect.",
  "Ask whether weekends bring a different rhythm or fewer interruptions.",
  "A nearby outdoor space may be important to the participant's sense of calm.",
  "The participant mentioned adapting plans when family needs change.",
  "Consider how time with neighbours fits into the wider daily routine.",
  "A quiet evening appears to help with the transition into the next day.",
  "Explore whether this practice has changed over the past few months.",
  "The participant described a small but meaningful moment of support.",
  "Check the context of this observation before drawing conclusions.",
];
const tagExamples = [
  "Daily routines", "Wellbeing", "Community", "Morning", "Evening", "Family",
  "Work", "Rest", "Movement", "Shared meals", "Time outdoors", "Neighbourhood",
  "Support", "Change over time", "Quiet moments", "Weekends", "Connections",
  "Transitions", "Planning", "Follow-up",
];
const counts: Record<string, number> = { p1: 48, p2: 12, p3: 4, p4: 0 };

/** Preview searchable synthetic notes and tags without persisting edits. */
export default function MockNotes({ participantId, participantName, linkedMessage }: {
  participantId: string;
  participantName: string;
  linkedMessage: string;
}) {
  const [query, setQuery] = useState("");
  const [tagQuery, setTagQuery] = useState("");
  const [draft, setDraft] = useState("");
  const [tagsOpen, setTagsOpen] = useState(() => window.matchMedia("(min-width: 1001px)").matches);
  const total = counts[participantId] ?? 0;
  const notes = Array.from({ length: total }, (_, index) => ({
    id: index + 1,
    text: noteExamples[index % noteExamples.length],
    date: new Date(Date.UTC(2026, 11, 3 - index)),
    linked: index === 0 && linkedMessage,
  }));
  const tags = tagExamples.slice(0, participantId === "p1" ? tagExamples.length : total ? 5 : 0);
  const filteredNotes = notes.filter((note) => note.text.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const filteredTags = tags.filter((tag) => tag.toLocaleLowerCase().includes(tagQuery.trim().toLocaleLowerCase()));

  return <section className="notes-preview" aria-labelledby="notes-preview-heading">
    <header className="notes-preview-header">
      <div className="notes-preview-title"><div><p className="mock-kicker">PARTICIPANT WORKSPACE</p><h2 id="notes-preview-heading">Research notes</h2><p>Observations for {participantName}</p></div>
        <button type="button" className={`notes-tags-toggle${tagsOpen ? " active" : ""}`} aria-expanded={tagsOpen} aria-controls={tagsOpen ? "notes-preview-tags" : undefined} onClick={() => setTagsOpen((open) => !open)}><Tag aria-hidden="true" /> Participant tags <span>{tags.length}</span></button>
      </div>
      <div className="notes-search"><Search aria-hidden="true" /><label className="mock-visually-hidden" htmlFor="notes-preview-search">Search research notes</label><input id="notes-preview-search" type="search" placeholder="Search research notes" value={query} onChange={(event) => setQuery(event.target.value)} />{query && <button type="button" aria-label="Clear note search" onClick={() => setQuery("")}><X aria-hidden="true" /></button>}</div>
    </header>
    <div className="notes-preview-body">
      <div className="notes-preview-column">
        <div className="notes-list-heading"><span>RESEARCH NOTES</span><span role="status">{filteredNotes.length} of {total}</span></div>
        <div className="notes-timeline" tabIndex={0} aria-label={`${participantName} research notes`}>
          {filteredNotes.length ? <ol className="notes-list">{filteredNotes.map((note) => <li key={note.id}>
            <article className="notes-entry">
              <div className="notes-entry-heading"><span><NotebookPen aria-hidden="true" /> RESEARCH NOTE</span><time dateTime={note.date.toISOString()}>{note.date.toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}</time></div>
              <p>{note.text}</p>
              {note.linked && <button type="button" className="notes-linked-message" disabled title="Linked-message actions are not connected in this preview"><FileText aria-hidden="true" /> <span>Related message: {linkedMessage.length > 65 ? `${linkedMessage.slice(0, 65)}…` : linkedMessage}</span></button>}
            </article>
          </li>)}</ol> : <div className="notes-empty"><NotebookPen aria-hidden="true" /><p>{total === 0 ? "No research notes for this sample participant." : "No notes match your search."}</p>{query && <button type="button" onClick={() => setQuery("")}>Clear search</button>}</div>}
        </div>
        <div className="notes-composer">
          <div className="notes-composer-heading"><strong>New research note</strong><span>Preview only · nothing is saved</span></div>
          <div className="notes-composer-input"><label className="mock-visually-hidden" htmlFor="notes-preview-draft">New research note</label><textarea id="notes-preview-draft" placeholder="Write an observation…" value={draft} onChange={(event) => setDraft(event.target.value)} rows={2} /><button type="button" disabled title="Saving is not available in the design preview">Add note <Plus aria-hidden="true" /></button></div>
          <div className="notes-composer-footer"><button type="button" disabled title="Not available in the design preview"><Link2 aria-hidden="true" /> Link a message</button><span>Draft is temporary and not saved.</span></div>
        </div>
      </div>
      {tagsOpen && <aside id="notes-preview-tags" className="notes-tags-panel" aria-labelledby="notes-tags-heading">
        <div className="notes-tags-heading"><div><p className="mock-kicker">PARTICIPANT CONTEXT</p><h3 id="notes-tags-heading">Tags <span>{tags.length}</span></h3></div><button type="button" className="mock-icon-button" aria-label="Close participant tags" onClick={() => setTagsOpen(false)}><X aria-hidden="true" /></button></div>
        <p>Tags belong to this participant, not individual notes.</p>
        <div className="notes-search notes-tag-search"><Search aria-hidden="true" /><label className="mock-visually-hidden" htmlFor="notes-preview-tag-search">Search participant tags</label><input id="notes-preview-tag-search" type="search" placeholder="Search tags" value={tagQuery} onChange={(event) => setTagQuery(event.target.value)} /></div>
        <div className="notes-tag-list" tabIndex={0} aria-label="Participant tags">
          {filteredTags.length ? <ul>{filteredTags.map((tag) => <li key={tag}><Tag aria-hidden="true" /> {tag}</li>)}</ul> : <p>{tags.length ? "No matching tags." : "No tags for this sample participant."}</p>}
        </div>
        <button type="button" className="notes-add-tag" disabled title="Adding tags is not available in the design preview"><Plus aria-hidden="true" /> Add participant tag</button>
      </aside>}
    </div>
  </section>;
}
