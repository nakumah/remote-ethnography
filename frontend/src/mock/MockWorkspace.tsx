import { useState } from "react";
import { Archive, ArrowDownToLine, ArrowLeft, ArrowUpRight, BookOpen, Check, ChevronDown, CircleHelp, FileUp, Images, Info, Languages, MessageCircle, MoreHorizontal, NotebookPen, PanelRightClose, PanelRightOpen, Plus, Search, Settings, ShieldCheck, UserRound, X } from "lucide-react";
import { ParticipantPanel, WorkspacePanel } from "./MockPanels";
import MockNotes from "./MockNotes";
import MockWorkflow from "./MockWorkflow";
import type { ParticipantView, WorkspaceView } from "./MockPanels";
import "./mock.css";

type Message = { sender: "participant" | "researcher"; text: string; time: string; translation?: string };
type Participant = { id: string; name: string; initials: string; color: string; last: string; time: string; unread?: number; messages: Message[] };

const participants: Participant[] = [
  { id: "p1", name: "Amélie D.", initials: "AD", color: "sage", last: "Le matin, je prends un moment…", time: "10:42", unread: 2, messages: [
    { sender: "researcher", text: "Bonjour Amélie, comment se déroule votre journée jusqu’ici ?", time: "10:18" },
    { sender: "participant", text: "Bonjour ! La journée commence doucement. J’essaie de prendre un peu de temps pour moi le matin.", time: "10:26", translation: "Hello! The day is starting slowly. I try to take a little time for myself in the morning." },
    { sender: "researcher", text: "Est-ce qu’il y a quelque chose que vous aimez faire pendant ce moment ?", time: "10:31" },
    { sender: "participant", text: "Le matin, je prends un moment pour marcher avant de commencer ma journée.", time: "10:42", translation: "In the morning, I take a moment to walk before starting my day." },
  ] },
  { id: "p2", name: "Noah M.", initials: "NM", color: "peach", last: "Merci, à bientôt !", time: "Yesterday", messages: [
    { sender: "researcher", text: "Merci de partager cela avec moi. Nous pouvons continuer quand vous le souhaitez.", time: "16:04" },
    { sender: "participant", text: "Merci, à bientôt !", time: "16:12", translation: "Thank you, see you soon!" },
  ] },
  { id: "p3", name: "Sofia K.", initials: "SK", color: "lilac", last: "Je vous envoie une petite note.", time: "Tuesday", unread: 1, messages: [
    { sender: "participant", text: "Je vous envoie une petite note sur ma semaine.", time: "14:20", translation: "I’m sending you a short note about my week." },
  ] },
  { id: "p4", name: "Jules R.", initials: "JR", color: "blue", last: "C’était différent cette semaine.", time: "Monday", messages: [
    { sender: "participant", text: "C’était différent cette semaine, mais j’ai trouvé un nouveau rythme.", time: "09:15", translation: "This week was different, but I found a new rhythm." },
  ] },
];

const tabs: { id: ParticipantView; label: string; icon: typeof MessageCircle }[] = [
  { id: "conversation", label: "Conversation", icon: MessageCircle },
  { id: "notes", label: "Notes & tags", icon: NotebookPen },
  { id: "workflow", label: "Translate & draft", icon: Languages },
  { id: "media", label: "Media", icon: Images },
  { id: "details", label: "Details", icon: UserRound },
];
const tools: { id: WorkspaceView; label: string; icon: typeof Search }[] = [
  { id: "search", label: "Search workspace", icon: Search },
  { id: "study", label: "Study settings", icon: BookOpen },
  { id: "providers", label: "Provider settings", icon: Settings },
  { id: "export", label: "Export", icon: ArrowDownToLine },
  { id: "backup", label: "Backup & restore", icon: Archive },
];

/** Render a synthetic participant's initials and sample color. */
function Avatar({ participant, large = false }: { participant: Participant; large?: boolean }) {
  return <div className={`mock-avatar ${participant.color}${large ? " large" : ""}`} aria-hidden="true">{participant.initials}</div>;
}

/** Preview a synthetic conversation with locally toggled translations. */
function MockConversation({ participant }: { participant: Participant }) {
  const [shownTranslations, setShownTranslations] = useState<Record<number, boolean>>({});

  return <div className="mock-chat">
    <div className="mock-chat-scroll" tabIndex={0} aria-label={`${participant.name} conversation preview`}>
      <div className="mock-chat-intro"><ShieldCheck aria-hidden="true" /><span>Original messages stay together with their context. This is a synthetic preview.</span></div>
      <div className="mock-date"><span>TODAY</span></div>
      <ol className="mock-messages">{participant.messages.map((message, index) => <li className={`mock-message-row ${message.sender}`} key={`${participant.id}-${index}`}>
        <div className="mock-bubble">
          {message.sender === "participant" && <span className="mock-sender">{participant.name}</span>}
          <p>{shownTranslations[index] && message.translation ? message.translation : message.text}</p>
          <div className="mock-bubble-footer">{message.translation ? <button type="button" onClick={() => setShownTranslations((current) => ({ ...current, [index]: !current[index] }))}><Languages aria-hidden="true" /> {shownTranslations[index] ? "Show original" : "Show translation"}</button> : <span>Original message</span>}<time>{message.time}</time></div>
        </div>
      </li>)}</ol>
    </div>
    <div className="mock-composer-wrap"><div className="mock-composer-heading"><strong>Add an original message</strong><span>Saved to the workspace, never sent to WhatsApp</span></div>
      <div className="mock-composer"><label className="mock-visually-hidden" htmlFor="mock-original-text">Original message preview</label><textarea id="mock-original-text" rows={1} placeholder="Paste or type an original message…" readOnly /><button type="button" disabled title="Not available in the design preview">Add message <ArrowUpRight aria-hidden="true" /></button></div>
      <div className="mock-composer-links"><button type="button" disabled><FileUp aria-hidden="true" /> Import WhatsApp .txt</button><button type="button" disabled><Plus aria-hidden="true" /> Add media</button><span>Preview only · nothing is saved</span></div>
    </div>
  </div>;
}

/** Show illustrative participant context and links to preview views. */
function ContextPanel({ participant, onView }: { participant: Participant; onView: (view: ParticipantView) => void }) {
  return <aside className="mock-context" aria-labelledby="mock-context-title">
    <div className="mock-context-title"><div><p className="mock-kicker">AT A GLANCE</p><h2 id="mock-context-title">Participant context</h2></div><Info aria-hidden="true" /></div>
    <div className="mock-context-profile"><Avatar participant={participant} large /><h3>{participant.name}</h3><p>Synthetic participant</p><span className="mock-status"><Check aria-hidden="true" /> Consent obtained</span></div>
    <div className="mock-context-section"><div className="mock-section-heading"><h3>Research notes</h3><button type="button" onClick={() => onView("notes")}>View all</button></div><p>Following daily routines and the moments that shape them.</p><div className="mock-tags"><span>Daily routines</span><span>Wellbeing</span></div></div>
    <div className="mock-context-section"><div className="mock-section-heading"><h3>Study context</h3><span>REV 2</span></div><p>Everyday rhythms</p><small>Exploring the small routines that shape everyday life.</small></div>
    <button className="mock-context-link" type="button" onClick={() => onView("details")}><UserRound aria-hidden="true" /> View participant details <ArrowUpRight aria-hidden="true" /></button>
  </aside>;
}

/** Render the isolated workspace design preview using synthetic participants. */
export default function MockWorkspace({ notesPreview = false, workflowPreview = false }: { notesPreview?: boolean; workflowPreview?: boolean }) {
  const initialView: ParticipantView = workflowPreview ? "workflow" : notesPreview ? "notes" : "conversation";
  const [selectedId, setSelectedId] = useState(participants[0].id);
  const [participantView, setParticipantView] = useState<ParticipantView>(initialView);
  const [workspaceView, setWorkspaceView] = useState<WorkspaceView | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [contextOpen, setContextOpen] = useState(!notesPreview && !workflowPreview);
  const [mobileOpen, setMobileOpen] = useState(notesPreview || workflowPreview);
  const participant = participants.find((item) => item.id === selectedId) ?? participants[0];
  const filtered = participants.filter((item) => item.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()) && (filter === "all" || item.unread));
  const previewActive = (notesPreview && participantView === "notes") || (workflowPreview && participantView === "workflow");

  /** Select a sample participant and open the configured preview view. */
  function showParticipant(item: Participant) {
    setSelectedId(item.id);
    setParticipantView(initialView);
    setWorkspaceView(null);
    setMobileOpen(true);
  }

  /** Open a workspace-level preview panel. */
  function showWorkspace(view: WorkspaceView) {
    setWorkspaceView(view);
    setMobileOpen(true);
  }

  return <div className={`mock-app${mobileOpen ? " mock-mobile-open" : ""}`}>
    <div className="mock-preview-bar"><span><span className="mock-preview-dot" /> DESIGN PREVIEW</span><p>Synthetic content only. No changes are saved or sent.</p><a href="/">Return to workspace <ArrowUpRight aria-hidden="true" /></a></div>
    <div className="mock-layout">
      <nav className="mock-rail" aria-label="Workspace navigation">
        <div className="mock-brand-mark" aria-label="Fieldnotes"><MessageCircle aria-hidden="true" /></div>
        <button type="button" className={`mock-rail-button ${workspaceView === null ? "active" : ""}`} aria-label="Conversations" title="Conversations" aria-current={workspaceView === null ? "page" : undefined} onClick={() => { setWorkspaceView(null); setMobileOpen(false); }}><MessageCircle aria-hidden="true" /></button>
        {tools.map(({ id, label, icon: Icon }) => <button key={id} type="button" className={`mock-rail-button ${workspaceView === id ? "active" : ""}`} aria-label={label} title={label} aria-current={workspaceView === id ? "page" : undefined} onClick={() => showWorkspace(id)}><Icon aria-hidden="true" /></button>)}
        <div className="mock-rail-bottom"><span className="mock-rail-help" title="Design preview"><CircleHelp aria-hidden="true" /></span><div className="mock-user-avatar" title="Researcher">R</div></div>
      </nav>
      <aside className="mock-list" aria-labelledby="mock-list-title">
        <div className="mock-list-heading"><div><p className="mock-kicker">FIELDNOTES</p><h1 id="mock-list-title">Conversations</h1></div><button className="mock-icon-button" type="button" disabled aria-label="Add participant (preview only)" title="Not available in the design preview"><Plus aria-hidden="true" /></button></div>
        <p className="mock-list-subtitle">Your participants, all in one place.</p>
        <div className="mock-search"><Search aria-hidden="true" /><label className="mock-visually-hidden" htmlFor="mock-participant-search">Search participants</label><input id="mock-participant-search" placeholder="Search participants" value={query} onChange={(event) => setQuery(event.target.value)} />{query && <button type="button" aria-label="Clear participant search" onClick={() => setQuery("")}><X aria-hidden="true" /></button>}</div>
        <div className="mock-filters"><button type="button" className={filter === "all" ? "active" : ""} aria-pressed={filter === "all"} onClick={() => setFilter("all")}>All <span>4</span></button><button type="button" className={filter === "unread" ? "active" : ""} aria-pressed={filter === "unread"} onClick={() => setFilter("unread")}>Unread</button></div>
        <div className="mock-list-label"><span>PARTICIPANTS</span><span>{filtered.length}</span></div>
        <div className="mock-participant-list">{filtered.map((item) => <button type="button" key={item.id} className={`mock-participant ${selectedId === item.id && !workspaceView ? "selected" : ""}`} onClick={() => showParticipant(item)} aria-current={selectedId === item.id && !workspaceView ? "true" : undefined}>
          <Avatar participant={item} /><span className="mock-participant-copy"><span><strong>{item.name}</strong><time>{item.time}</time></span><span><span className="mock-last-message">{item.last}</span>{item.unread && <b className="mock-unread" aria-label={`${item.unread} unread`}>{item.unread}</b>}</span></span>
        </button>)}{filtered.length === 0 && <p className="mock-no-results">No matching participants.</p>}</div>
        <div className="mock-list-footer"><div className="mock-study-icon"><BookOpen aria-hidden="true" /></div><div><span>CURRENT STUDY</span><strong>Everyday rhythms</strong></div><ChevronDown aria-hidden="true" /></div>
      </aside>
      <main className="mock-main">
        {workspaceView ? <><header className="mock-main-header mock-global-header"><button className="mock-mobile-back mock-icon-button" type="button" aria-label="Back to conversations" onClick={() => setMobileOpen(false)}><ArrowLeft aria-hidden="true" /></button><div><p className="mock-kicker">FIELDNOTES / WORKSPACE</p><h2>{tools.find((item) => item.id === workspaceView)?.label}</h2></div><span className="mock-header-badge">Design preview</span></header><WorkspacePanel view={workspaceView} /></> : <>
          <header className="mock-main-header">
            <button className="mock-mobile-back mock-icon-button" type="button" aria-label="Back to conversations" onClick={() => setMobileOpen(false)}><ArrowLeft aria-hidden="true" /></button>
            <Avatar participant={participant} /><div className="mock-header-name"><h2>{participant.name}</h2><p><span /> French · Consent obtained</p></div>
            <div className="mock-header-actions"><button className="mock-icon-button" type="button" disabled aria-label="Search conversation (preview only)" title="Not available in the design preview"><Search aria-hidden="true" /></button>{!previewActive && <button className="mock-icon-button mock-context-toggle" type="button" aria-label={contextOpen ? "Hide participant context" : "Show participant context"} aria-pressed={contextOpen} onClick={() => setContextOpen((open) => !open)}>{contextOpen ? <PanelRightClose aria-hidden="true" /> : <PanelRightOpen aria-hidden="true" />}</button>}<button className="mock-icon-button" type="button" disabled aria-label="Conversation actions (preview only)" title="Not available in the design preview"><MoreHorizontal aria-hidden="true" /></button></div>
          </header>
          <nav className="mock-tabs" aria-label="Participant views">{tabs.map(({ id, label, icon: Icon }) => <button type="button" key={id} className={participantView === id ? "active" : ""} aria-current={participantView === id ? "page" : undefined} onClick={() => setParticipantView(id)}><Icon aria-hidden="true" />{label}</button>)}</nav>
          <div className="mock-content"><div className="mock-primary">{participantView === "conversation" ? <MockConversation key={participant.id} participant={participant} /> : notesPreview && participantView === "notes" ? <MockNotes key={participant.id} participantId={participant.id} participantName={participant.name} linkedMessage={participant.messages.find((message) => message.sender === "participant")?.text ?? ""} /> : workflowPreview && participantView === "workflow" ? <MockWorkflow key={participant.id} participantId={participant.id} messages={participant.messages} /> : <ParticipantPanel key={`${participant.id}-${participantView}`} view={participantView} name={participant.name} sampleId={participant.id} />}</div>{contextOpen && !previewActive && <ContextPanel participant={participant} onView={setParticipantView} />}</div>
        </>}
      </main>
    </div>
  </div>;
}
