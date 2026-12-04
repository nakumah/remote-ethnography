import { useState } from "react";
import { ArrowDownToLine, AudioLines, Check, FileText, Film, Image, LockKeyhole, Plus, Search, Sparkles } from "lucide-react";

export type ParticipantView = "conversation" | "notes" | "workflow" | "media" | "details";
export type WorkspaceView = "search" | "study" | "providers" | "export" | "backup";

type Props = { view: Exclude<ParticipantView, "conversation">; name: string; sampleId: string };

const stages = ["Message translation", "Response draft", "Response translation", "Final review"];

/** Render an unavailable action in the design preview. */
function PreviewAction({ children }: { children: string }) {
  return <button className="mock-action" type="button" disabled title="Not available in the design preview">{children}</button>;
}

/** Render illustrative participant-level content for the selected preview. */
export function ParticipantPanel({ view, name, sampleId }: Props) {
  const [stage, setStage] = useState(0);

  if (view === "notes") return <section className="mock-page" aria-labelledby="mock-notes-title">
    <div className="mock-page-heading"><div><p className="mock-kicker">PARTICIPANT WORKSPACE</p><h2 id="mock-notes-title">Research notes &amp; tags</h2><p>Illustrative examples shared across participant previews.</p></div><PreviewAction>Add note</PreviewAction></div>
    <div className="mock-page-grid">
      <div className="mock-stack">
        <div className="mock-section-heading"><h3>Notes</h3><span>2 notes</span></div>
        <article className="mock-paper"><div className="mock-paper-top"><span className="mock-dot-label">Field note</span><time>12 Nov</time></div><h4>A familiar morning routine</h4><p>The participant describes a quieter start to the day and making time for a walk before work.</p><div className="mock-linked"><FileText aria-hidden="true" /> Linked to “Le matin, je prends…”</div></article>
        <article className="mock-paper"><div className="mock-paper-top"><span className="mock-dot-label">Observation</span><time>10 Nov</time></div><h4>Possible follow-up</h4><p>Ask what makes it easier to keep this routine on busier days.</p></article>
      </div>
      <aside className="mock-paper mock-tags-card"><h3>Participant tags</h3><p>Topics you are following with {name}.</p><div className="mock-tags"><span>Daily routines</span><span>Wellbeing</span><span>Community</span></div><button type="button" className="mock-text-button" disabled><Plus aria-hidden="true" /> Add tag</button></aside>
    </div>
  </section>;

  if (view === "workflow") return <section className="mock-page" aria-labelledby="mock-workflow-title">
    <div className="mock-page-heading"><div><p className="mock-kicker">REVIEW WORKSPACE</p><h2 id="mock-workflow-title">Translation &amp; drafting</h2><p>Work through each step at your own pace. Nothing is sent automatically.</p></div></div>
    <nav className="mock-steps" aria-label="Preview workflow stages">{stages.map((label, index) => <button key={label} type="button" className={index === stage ? "active" : ""} aria-current={index === stage ? "step" : undefined} onClick={() => setStage(index)}><span>{index + 1}</span><b>{label}</b></button>)}</nav>
    <div className="mock-workflow-card"><div className="mock-workflow-icon"><Sparkles aria-hidden="true" /></div><div><p className="mock-kicker">STEP {stage + 1} OF 4</p><h3>{stages[stage]}</h3><p>{[
      "Choose an original message and review a suggested translation alongside it.",
      "Select conversation excerpts and prepare a research-aligned response for review.",
      "Translate an approved response and refine the wording before continuing.",
      "Review the final text, copy it, and record a manual send when you are ready.",
    ][stage]}</p></div></div>
    <div className="mock-sample-pair"><div><span>ORIGINAL MESSAGE</span><p>Le matin, je prends un moment pour marcher avant de commencer ma journée.</p></div><div><span>REVIEWED TRANSLATION</span><p>In the morning, I take a moment to walk before starting my day.</p></div></div>
    <p className="mock-preview-hint">Preview content only. Translation and drafting actions are not connected.</p>
  </section>;

  if (view === "media") return <section className="mock-page" aria-labelledby="mock-media-title">
    <div className="mock-page-heading"><div><p className="mock-kicker">PARTICIPANT WORKSPACE</p><h2 id="mock-media-title">Media library</h2><p>Original files shared in this conversation, in one place.</p></div><PreviewAction>Add media</PreviewAction></div>
    <div className="mock-media-grid">
      {[{ icon: Image, kind: "IMAGE", title: "Morning walk.jpg", detail: "12 Nov · Linked to a message", tone: "sage" }, { icon: AudioLines, kind: "AUDIO", title: "Voice note.m4a", detail: "10 Nov · Original audio", tone: "sand" }, { icon: Film, kind: "VIDEO", title: "A short clip.mp4", detail: "8 Nov · Original video", tone: "blue" }].map(({ icon: Icon, kind, title, detail, tone }) => <article className="mock-media-card" key={title}><div className={`mock-media-art ${tone}`}><Icon aria-hidden="true" /><span>{kind}</span></div><div><h3>{title}</h3><p>{detail}</p></div></article>)}
    </div>
    <p className="mock-preview-hint">These are illustrative placeholders, not actual media files.</p>
  </section>;

  return <section className="mock-page" aria-labelledby="mock-details-title">
    <div className="mock-page-heading"><div><p className="mock-kicker">PARTICIPANT WORKSPACE</p><h2 id="mock-details-title">Participant details</h2><p>Profile and consent information for this conversation.</p></div><PreviewAction>Edit details</PreviewAction></div>
    <div className="mock-detail-card"><div className="mock-profile"><div className="mock-avatar large">{name.split(" ").map((word) => word[0]).join("")}</div><div><h3>{name}</h3><p>Participant · Synthetic profile</p></div></div>
      <dl className="mock-details"><div><dt>Participant ID</dt><dd>DEMO-{sampleId.slice(1).padStart(3, "0")}</dd></div><div><dt>Preferred language</dt><dd>French</dd></div><div><dt>Consent status</dt><dd><span className="mock-status"><Check aria-hidden="true" /> Obtained</span></dd></div><div><dt>Conversation status</dt><dd>Active</dd></div></dl>
    </div><p className="mock-preview-hint">This profile is illustrative and cannot be edited.</p>
  </section>;
}

const workspaceInfo: Record<WorkspaceView, { kicker: string; title: string; description: string }> = {
  search: { kicker: "FIND IN YOUR WORKSPACE", title: "Search", description: "Find participants, messages, notes and tags across your study." },
  study: { kicker: "WORKSPACE SETTINGS", title: "Study settings", description: "Keep the context and boundaries for your research in one place." },
  providers: { kicker: "WORKSPACE SETTINGS", title: "Provider settings", description: "Review where external processing is enabled and how consent is handled." },
  export: { kicker: "WORKSPACE TOOLS", title: "Export", description: "Prepare participant records for a secure export." },
  backup: { kicker: "WORKSPACE TOOLS", title: "Backup & restore", description: "Protect a snapshot of your workspace and recover it separately." },
};

/** Render an unconnected workspace-tool preview. */
export function WorkspacePanel({ view }: { view: WorkspaceView }) {
  const info = workspaceInfo[view];
  return <section className="mock-page" aria-labelledby="mock-workspace-title">
    <div className="mock-page-heading"><div><p className="mock-kicker">{info.kicker}</p><h2 id="mock-workspace-title">{info.title}</h2><p>{info.description}</p></div></div>
    {view === "search" && <div className="mock-paper mock-wide-paper"><label className="mock-field-label" htmlFor="mock-workspace-search">Search your study</label><div className="mock-search large"><Search aria-hidden="true" /><input id="mock-workspace-search" placeholder="Search messages, notes and participants" readOnly /></div><p className="mock-preview-hint">Search is not connected in this preview.</p></div>}
    {view === "study" && <div className="mock-paper mock-wide-paper"><p className="mock-kicker">CURRENT STUDY</p><h3>Everyday rhythms</h3><p>A synthetic study exploring the small routines that shape everyday life.</p><div className="mock-divider" /><div className="mock-setting-row"><div><strong>Research focus</strong><p>Daily practices, changes and sources of support</p></div><span>Revision 2</span></div></div>}
    {view === "providers" && <div className="mock-paper mock-wide-paper"><div className="mock-setting-row"><div><h3>External providers</h3><p>Provider access is controlled separately from participant consent.</p></div><span className="mock-muted-badge"><LockKeyhole aria-hidden="true" /> Disabled</span></div><div className="mock-divider" /><p>Enable a provider only after reviewing consent, terms and data handling. This preview does not use any providers.</p></div>}
    {view === "export" && <div className="mock-paper mock-wide-paper"><div className="mock-icon-heading"><ArrowDownToLine aria-hidden="true" /><div><h3>Export participant records</h3><p>Select a format and review what will be included before downloading.</p></div></div><div className="mock-tags"><span>Plain text</span><span>Word</span><span>PDF</span></div><p className="mock-preview-hint">Exports are not available in the design preview.</p></div>}
    {view === "backup" && <div className="mock-paper mock-wide-paper"><div className="mock-icon-heading"><LockKeyhole aria-hidden="true" /><div><h3>Encrypted workspace backup</h3><p>Keep an encrypted backup and its recovery key in separate, safe locations.</p></div></div><div className="mock-divider" /><p>Restore creates a separate workspace and never replaces your active data.</p><p className="mock-preview-hint">Backup and restore are not connected in the design preview.</p></div>}
  </section>;
}
