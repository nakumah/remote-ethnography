import { useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, ChevronRight, FileCheck, Languages, List, Plus, RefreshCw, Save, Search, X } from "lucide-react";
import "./mock-workflow.css";

type SampleMessage = { sender: "participant" | "researcher"; text: string; time: string; translation?: string };
type PreviewMessage = SampleMessage & { id: string };
type PreviewVersion = { number: number; status: "approved" | "draft"; text: string };
type PreviewTranslation = { id: string; versions: PreviewVersion[] };

const stages = ["Message translation", "Response draft", "Response translation", "Final review"];
const additionalMessages = [
  "Je prends parfois le même chemin pour retrouver un peu de calme.",
  "Quand la journée est chargée, je garde quelques minutes pour respirer.",
  "Le week-end, nous partageons souvent un repas avec nos voisins.",
  "Ce petit moment me permet de commencer la journée autrement.",
  "Il y a des jours où les plans changent et je dois m'adapter.",
  "J'aime passer un peu de temps dehors après le travail.",
];
const sampleTranslations = [
  "I sometimes take the same route to find a little calm.",
  "When the day is busy, I keep a few minutes to breathe.",
  "On weekends, we often share a meal with our neighbours.",
  "This small moment helps me start the day differently.",
  "Some days plans change and I need to adapt.",
  "I like to spend a little time outside after work.",
];
const researcherTranslations: Record<string, string> = {
  "Bonjour Amélie, comment se déroule votre journée jusqu’ici ?": "Hello Amélie, how is your day going so far?",
  "Est-ce qu’il y a quelque chose que vous aimez faire pendant ce moment ?": "Is there something you like to do during that time?",
  "Merci de partager cela avec moi. Nous pouvons continuer quand vous le souhaitez.": "Thank you for sharing that with me. We can continue whenever you like.",
};
const alternateTranslations: Record<string, string> = {
  "Bonjour Amélie, comment se déroule votre journée jusqu’ici ?": "Hi Amélie, how has your day been so far?",
  "Merci de partager cela avec moi. Nous pouvons continuer quand vous le souhaitez.": "Thank you for sharing. We can pick this up whenever you're ready.",
};

/** Create illustrative translation versions for a sample message. */
function translationsFor(message: PreviewMessage, index: number, participantId: string): PreviewTranslation[] {
  if (participantId === "p4" || index % 4 === 1) return [];
  const text = message.translation ?? researcherTranslations[message.text];
  if (!text) return [];
  return [
    { id: `${message.id}-a`, versions: [
      { number: 1, status: "draft", text: alternateTranslations[message.text] ?? text },
      { number: 2, status: "approved", text },
    ] },
    ...(index % 3 === 0 ? [{ id: `${message.id}-b`, versions: [
      { number: 1, status: "draft" as const, text: alternateTranslations[message.text] ?? text },
    ] }] : []),
  ];
}

/** Display editable temporary translation text and synthetic version history. */
function TranslationCard({ translation, source, editedText, onEdit }: { translation: PreviewTranslation; source: "message" | "response"; editedText?: string; onEdit: (text: string) => void }) {
  const latest = translation.versions[translation.versions.length - 1];
  return <article className="wf-preview-card">
    <div className="wf-preview-card-heading"><div><p className="mock-kicker">TRANSLATION · {source === "message" ? "FRENCH → ENGLISH" : "ENGLISH → FRENCH"}</p><h4>{source === "message" ? "Message translation" : "Response translation"}</h4></div><span className={`wf-preview-status ${latest.status}`}>{latest.status === "approved" && <Check aria-hidden="true" />}{latest.status}</span></div>
    <p className="wf-preview-meta">Version {latest.number} · Synthetic provider · Study revision 2</p>
    <label htmlFor={`wf-edit-${translation.id}`}>Editable translation</label>
    <textarea id={`wf-edit-${translation.id}`} rows={3} value={editedText ?? latest.text} onChange={(event) => onEdit(event.target.value)} />
    {editedText !== undefined && editedText !== latest.text && <p className="wf-preview-edit-hint">Temporary edit only; the status describes the sample version.</p>}
    <div className="wf-preview-actions"><button type="button" disabled title="Saving is not available in the design preview"><Save aria-hidden="true" />Save edit</button><button type="button" disabled title="Approval is not available in the design preview"><Check aria-hidden="true" />Approve</button><button type="button" disabled title="No provider is called in the design preview"><RefreshCw aria-hidden="true" />Re-translate {source === "message" ? "original" : "response"}</button></div>
    <details className="wf-preview-history"><summary>Version history ({translation.versions.length})</summary><ol>{translation.versions.slice().reverse().map((version) => <li key={version.number}><strong>Version {version.number} · {version.status}</strong><p>{version.text}</p></li>)}</ol></details>
  </article>;
}

/** Preview translation request controls without calling a provider. */
function TranslationModal({ message, onClose }: { message: PreviewMessage; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  /** Close the preview dialog and notify its parent. */
  function close() { dialog.current?.close(); onClose(); }
  return <dialog ref={dialog} className="wf-preview-modal" aria-labelledby="wf-modal-title" onCancel={(event) => { event.preventDefault(); close(); }} onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); close(); } }}>
    <div className="wf-preview-modal-heading"><div><p className="mock-kicker">DESIGN PREVIEW</p><h2 id="wf-modal-title">New message translation</h2></div><button type="button" className="mock-icon-button" aria-label="Close translation preview" onClick={close}><X aria-hidden="true" /></button></div>
    <p>Translate this original message. This preview does not call a provider or save anything.</p>
    <div className="wf-preview-original"><span>ORIGINAL MESSAGE · {message.sender.toUpperCase()}</span><p>{message.text}</p></div>
    <label htmlFor="wf-preview-language">Translation direction</label><select id="wf-preview-language" defaultValue="fr-en"><option value="fr-en">French → English</option><option value="en-fr">English → French</option></select>
    <p className="wf-preview-modal-note">In the live workflow, external processing requires provider and consent checks and explicit confirmation.</p>
    <div className="wf-preview-modal-actions"><button type="button" disabled title="No provider is called in the design preview"><Languages aria-hidden="true" />Request translation</button><button type="button" onClick={close}>Close</button></div>
  </dialog>;
}

/** Demonstrate workflow stages and temporary edits using synthetic data. */
export default function MockWorkflow({ participantId, messages }: { participantId: string; messages: SampleMessage[] }) {
  const examples: PreviewMessage[] = [
    ...messages.map((message, index) => ({ ...message, id: `original-${index}` })),
    ...(participantId === "p1" ? Array.from({ length: 18 }, (_, index) => ({
      id: `extra-${index}`, sender: "participant" as const, text: additionalMessages[index % additionalMessages.length],
      time: `Example ${index + 1}`, translation: sampleTranslations[index % sampleTranslations.length],
    })) : []),
  ];
  const [stage, setStage] = useState(0);
  const [selectedId, setSelectedId] = useState(examples[0]?.id ?? "");
  const [query, setQuery] = useState("");
  const [listOpen, setListOpen] = useState(() => window.matchMedia("(min-width: 851px)").matches);
  const [modalOpen, setModalOpen] = useState(false);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [draftText, setDraftText] = useState("Thank you for sharing this moment. What makes it meaningful for you?");
  const [finalText, setFinalText] = useState("Merci de partager ce moment. Qu'est-ce qui le rend important pour vous ?");
  const stageNav = useRef<HTMLElement>(null);
  useEffect(() => { stageNav.current?.querySelector('[aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "nearest" }); }, [stage]);
  const selected = examples.find((item) => item.id === selectedId);
  const selectedIndex = examples.findIndex((item) => item.id === selectedId);
  const filtered = examples.filter((item) => item.text.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const translations = selected ? translationsFor(selected, selectedIndex, participantId) : [];
  const responseTranslation: PreviewTranslation = { id: "response", versions: [
    { number: 1, status: "draft", text: "Merci de partager ce moment. Qu'est-ce qui le rend important pour vous ?" },
    { number: 2, status: "approved", text: "Merci de partager ce moment. Qu'est-ce qui le rend important pour vous ?" },
  ] };

  return <section className="wf-preview" aria-labelledby="wf-preview-heading">
    <header className="wf-preview-header"><div><p className="mock-kicker">REVIEW WORKSPACE · SYNTHETIC PREVIEW</p><h2 id="wf-preview-heading">Translation &amp; drafting</h2></div><span>Nothing is saved or sent</span></header>
    <nav ref={stageNav} className="wf-preview-stages" aria-label="Translation and drafting stages"><ol>{stages.map((label, index) => <li key={label}><button type="button" className={index === stage ? "active" : ""} aria-current={index === stage ? "step" : undefined} onClick={() => setStage(index)}><span>{index + 1}</span>{label}</button></li>)}</ol></nav>
    <div className="wf-preview-content">
      {stage === 0 ? <div className="wf-preview-translation">
        {listOpen && <aside className="wf-preview-messages" aria-labelledby="wf-message-heading">
          <div className="wf-preview-messages-title"><div><p className="mock-kicker">PARTICIPANT CONVERSATION</p><h3 id="wf-message-heading">Original messages <span>{examples.length}</span></h3></div><button type="button" className="mock-icon-button wf-preview-list-close" aria-label="Close original messages" onClick={() => setListOpen(false)}><X aria-hidden="true" /></button></div>
          <div className="wf-preview-search"><Search aria-hidden="true" /><label className="mock-visually-hidden" htmlFor="wf-message-search">Search original messages</label><input id="wf-message-search" type="search" placeholder="Search messages" value={query} onChange={(event) => setQuery(event.target.value)} /></div>
          <div className="wf-preview-message-scroll" tabIndex={0} aria-label="Original message list">{filtered.length ? <ul>{filtered.map((item) => {
            const index = examples.findIndex((entry) => entry.id === item.id);
            const count = translationsFor(item, index, participantId).length;
            return <li key={item.id}><button type="button" className={selectedId === item.id ? "selected" : ""} aria-pressed={selectedId === item.id} onClick={() => { setSelectedId(item.id); if (window.matchMedia("(max-width: 850px)").matches) setListOpen(false); }}><span><strong>{item.sender === "participant" ? "Participant" : "Researcher"}</strong><small>{item.time}</small></span><span className="wf-preview-message-snippet">{item.text}</span><small>{count} {count === 1 ? "translation" : "translations"}</small></button></li>;
          })}</ul> : <p>No matching messages.</p>}</div>
        </aside>}
        <div className="wf-preview-detail">
          <div className="wf-preview-detail-header"><div><p className="mock-kicker">MESSAGE TRANSLATION</p><h3>Selected original</h3></div><button type="button" className="wf-preview-list-toggle" aria-expanded={listOpen} onClick={() => setListOpen((open) => !open)}><List aria-hidden="true" />{listOpen ? "Hide messages" : "Show messages"}</button></div>
          <div className="wf-preview-detail-scroll" tabIndex={0} aria-label="Selected message translations">
            {selected ? <><div className="wf-preview-original"><span>ORIGINAL MESSAGE · {selected.sender.toUpperCase()}</span><p>{selected.text}</p></div>
              <div className="wf-preview-section-heading"><div><h3>Translations <span>{translations.length}</span></h3><p>Review drafts and approved versions for this original.</p></div><button type="button" onClick={() => setModalOpen(true)}><Plus aria-hidden="true" />New translation</button></div>
              {translations.length ? <div className="wf-preview-card-list">{translations.map((translation) => <TranslationCard key={translation.id} translation={translation} source="message" editedText={edits[translation.id]} onEdit={(text) => setEdits((current) => ({ ...current, [translation.id]: text }))} />)}</div> : <div className="wf-preview-empty"><Languages aria-hidden="true" /><p>No translations for this message yet.</p><button type="button" onClick={() => setModalOpen(true)}>New translation</button></div>}</> : <p className="wf-preview-empty">Choose an original message.</p>}
          </div>
        </div>
      </div> : <div className="wf-preview-stage-scroll" tabIndex={0} aria-label={`${stages[stage]} preview`}>
        {stage === 1 && <><div className="wf-preview-stage-heading"><p className="mock-kicker">STEP 2 · RESPONSE DRAFT</p><h3>Prepare a response</h3><p>Response drafts may use multiple original excerpts and study context.</p></div><div className="wf-preview-original"><span>SELECTED ORIGINAL EXCERPTS · {Math.min(examples.length, 2)}</span>{examples.slice(0, 2).map((item) => <p key={item.id}>{item.text}</p>)}</div><div className="wf-preview-section-heading"><h3>Response drafts <span>1</span></h3><button type="button" disabled title="No provider is called in the design preview"><Plus aria-hidden="true" />New draft</button></div><article className="wf-preview-card"><div className="wf-preview-card-heading"><h4>Response draft · English</h4><span className="wf-preview-status approved"><Check aria-hidden="true" />approved</span></div><p className="wf-preview-meta">Version 2 · Synthetic provider · Study revision 2</p><label htmlFor="wf-response-draft">Editable response draft</label><textarea id="wf-response-draft" rows={3} value={draftText} onChange={(event) => setDraftText(event.target.value)} />{draftText !== "Thank you for sharing this moment. What makes it meaningful for you?" && <p className="wf-preview-edit-hint">Temporary edit only; the status describes the sample version.</p>}<div className="wf-preview-actions"><button type="button" disabled title="Not available in the design preview"><Save aria-hidden="true" />Save edit</button><button type="button" disabled title="Not available in the design preview"><Check aria-hidden="true" />Approve</button></div><details className="wf-preview-history"><summary>Version history (2)</summary><ol><li><strong>Version 2 · approved</strong><p>Thank you for sharing this moment. What makes it meaningful for you?</p></li><li><strong>Version 1 · draft</strong><p>Thank you for sharing. What makes this moment important?</p></li></ol></details></article></>}
        {stage === 2 && <><div className="wf-preview-stage-heading"><p className="mock-kicker">STEP 3 · RESPONSE TRANSLATION</p><h3>Translate an approved response</h3><p>Review translations against the approved response draft.</p></div><div className="wf-preview-original"><span>APPROVED RESPONSE DRAFT · ENGLISH</span><p>Thank you for sharing this moment. What makes it meaningful for you?</p></div><div className="wf-preview-section-heading"><h3>Response translations <span>1</span></h3><button type="button" disabled title="No provider is called in the design preview"><Plus aria-hidden="true" />New translation</button></div><TranslationCard translation={responseTranslation} source="response" editedText={edits.response} onEdit={(text) => setEdits((current) => ({ ...current, response: text }))} /></>}
        {stage === 3 && <><div className="wf-preview-stage-heading"><p className="mock-kicker">STEP 4 · FINAL REVIEW</p><h3>Review before sending manually</h3><p>Confirm the exact response and its provenance. Nothing is sent from this workspace.</p></div><div className="wf-preview-original"><span>APPROVED RESPONSE DRAFT · ENGLISH</span><p>Thank you for sharing this moment. What makes it meaningful for you?</p></div><article className="wf-preview-card"><div className="wf-preview-card-heading"><h4>Final French response</h4><span className="wf-preview-status draft">review</span></div><p className="wf-preview-meta">Based on approved response translation · Version 2</p><label htmlFor="wf-final">Review text</label><textarea id="wf-final" rows={4} value={finalText} onChange={(event) => setFinalText(event.target.value)} /><div className="wf-preview-actions"><button type="button" disabled title="Not available in the design preview"><FileCheck aria-hidden="true" />Approve final text</button><button type="button" disabled title="Not available in the design preview">Copy for manual sending</button></div></article></>}
      </div>}
    </div>
    <footer className="wf-preview-footer"><button type="button" disabled={stage === 0} onClick={() => setStage((current) => current - 1)}><ChevronLeft aria-hidden="true" />Previous stage</button><span>Step {stage + 1} of {stages.length}</span><button type="button" disabled={stage === stages.length - 1} onClick={() => setStage((current) => current + 1)}>Next stage<ChevronRight aria-hidden="true" /></button></footer>
    {modalOpen && selected && <TranslationModal message={selected} onClose={() => setModalOpen(false)} />}
  </section>;
}
