import { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Clipboard,
  FileCheck,
  Languages,
  List,
  MessageSquareText,
  Pencil,
  Plus,
  RefreshCw,
  Save,
  Search,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import type { Message } from "./types";
import type { ReactNode } from "react";
import MessagePicker from "./features/MessagePicker";
import { useToast } from "./Toast";
import WorkflowMessages from "./features/WorkflowMessages";
import "./features/workflow.css";

type Request = <T>(
  path: string,
  options?: RequestInit,
  csrf?: string,
) => Promise<T>;
type ErrorHandler = (error: unknown, setter: (message: string) => void) => void;
type Status = "draft" | "approved" | "rejected";
type SourceMessage = Pick<Message, "id" | "sender" | "original_text">;
type Version = {
  id: string;
  version: number;
  text: string;
  status: Status;
  created_at: string;
  metadata: {
    rationale?: string;
    tags?: string[];
    uncertainty?: string;
    missing_context?: string;
  };
};
export type Artifact = {
  id: string;
  kind: "translation" | "draft";
  provider: string;
  model: string;
  study_revision_id: string;
  source: {
    type?: "message" | "draft";
    message?: SourceMessage;
    messages?: SourceMessage[];
    draft_version_id?: string;
    text?: string;
    source_language?: string;
    target_language?: string;
  };
  versions: Version[];
};
type FinalReview = {
  id: string;
  draft_version_id: string;
  translation_version_id: string | null;
  participant_translation_version_id: string | null;
  french_text: string;
  created_at: string;
  conversation_link: { review_id: string; created_at: string } | null;
  actions: {
    id: string;
    action: "copied" | "sent";
    created_at: string;
    sent_at: string | null;
    note: string | null;
  }[];
};

/** Return the most recently appended version of an artifact. */
const latest = (artifact: Artifact) =>
  artifact.versions[artifact.versions.length - 1];
/** Format a stored timestamp using the browser's locale. */
const date = (value: string) => new Date(value).toLocaleString();
const STAGES = [
  "Message translation",
  "Response draft",
  "Response translation",
  "Final review",
] as const;
const STAGE_ICONS = [Languages, Pencil, Languages, FileCheck] as const;

/** Coordinate translation, drafting, approvals, and manual final-review actions. */
export default function Workflow({
  participantId,
  consent,
  csrf,
  request,
  onError,
  translationTarget,
  onOpenProviderSettings,
  reviewTarget,
  onConversationChanged,
}: {
  participantId: string;
  consent: "unknown" | "obtained" | "not_obtained" | "withdrawn";
  csrf: string;
  request: Request;
  onError: ErrorHandler;
  translationTarget: { message: Message } | null;
  onOpenProviderSettings: () => void;
  reviewTarget: { id: string } | null;
  onConversationChanged: () => void;
}) {
  const base = `/participants/${encodeURIComponent(participantId)}`;
  const [stage, setStage] = useState(0);
  const [study, setStudy] = useState<{
    revision_id: string;
    revision: number;
  } | null>(null);
  const [translations, setTranslations] = useState<Artifact[]>([]);
  const [drafts, setDrafts] = useState<Artifact[]>([]);
  const [reviews, setReviews] = useState<FinalReview[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const notify = useToast();
  /** Surface request errors both in the relevant view and as notifications. */
  const workflowError = useCallback(
    (err: unknown, setter: (message: string) => void) => {
      onError(err, (message) => {
        setter(message);
        notify(message, "error");
      });
    },
    [onError, notify],
  );
  /** Display a workflow error notification. */
  const showError = useCallback(
    (message: string) => notify(message, "error"),
    [notify],
  );
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const [message, setMessage] = useState<Message | null>(null);
  const [draftVersionId, setDraftVersionId] = useState("");
  const [messageLanguage, setMessageLanguage] = useState<"fr" | "en">("fr");
  const [draftLanguage, setDraftLanguage] = useState<"fr" | "en">("en");
  const [selectedMessages, setSelectedMessages] = useState<Message[]>([]);
  const [picker, setPicker] = useState(false);
  const [override, setOverride] = useState(false);
  const [finalDraft, setFinalDraft] = useState("");
  const [finalTranslation, setFinalTranslation] = useState("");
  const [participantTranslation, setParticipantTranslation] = useState("");
  const [frenchText, setFrenchText] = useState("");
  const [translationModal, setTranslationModal] = useState<
    "message" | "draft" | null
  >(null);
  const [draftModal, setDraftModal] = useState(false);
  const [approvedPanelOpen, setApprovedPanelOpen] = useState(
    () => window.matchMedia("(min-width: 1101px)").matches,
  );
  const [listOpen, setListOpen] = useState(
    () => window.matchMedia("(min-width: 851px)").matches,
  );
  const [artifactQuery, setArtifactQuery] = useState("");
  const [selectedDraftId, setSelectedDraftId] = useState("");
  const [selectedReviewId, setSelectedReviewId] = useState("");
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [sendEdits, setSendEdits] = useState<
    Record<string, { sentAt: string; note: string }>
  >({});
  const stageNav = useRef<HTMLElement>(null);
  const listToggle = useRef<HTMLButtonElement>(null);
  const approvedToggle = useRef<HTMLButtonElement>(null);
  const sourceKind = translationModal ?? (stage === 2 ? "draft" : "message");
  const sourceLanguage =
    sourceKind === "draft" ? draftLanguage : messageLanguage;
  /** Retain unsaved text per artifact while navigating the workflow. */
  const editArtifact = (artifact: Artifact, text: string) =>
    setEdits((current) => ({ ...current, [artifact.id]: text }));
  const filterText = artifactQuery.trim().toLocaleLowerCase();
  const selectedDraft =
    drafts.find((item) => item.id === selectedDraftId) ?? drafts[0];
  const selectedReview = reviews.find((item) => item.id === selectedReviewId);
  /** Hide the source list and return focus to its toggle. */
  function closeList() {
    setListOpen(false);
    listToggle.current?.focus();
  }
  /** Hide the source list after selection on narrow screens. */
  function selectFromList() {
    if (window.matchMedia("(max-width: 850px)").matches) closeList();
  }
  useEffect(() => {
    if (stageNav.current?.getClientRects().length)
      stageNav.current
        .querySelector('[aria-current="step"]')
        ?.scrollIntoView({ block: "nearest", inline: "nearest" });
    setArtifactQuery("");
  }, [stage]);

  useEffect(() => {
    if (translationTarget) {
      setStage(0);
      setMessage(translationTarget.message);
    }
  }, [translationTarget]);

  useEffect(() => {
    if (reviewTarget) {
      setStage(3);
      setSelectedReviewId(reviewTarget.id);
    }
  }, [reviewTarget]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError("");
    Promise.all([
      request<{ revision_id: string; revision: number } | null>("/study"),
      request<Artifact[]>(`${base}/translations`),
      request<Artifact[]>(`${base}/drafts`),
      request<FinalReview[]>(`${base}/final-reviews`),
    ])
      .then(([currentStudy, savedTranslations, savedDrafts, savedReviews]) => {
        if (!active) return;
        setStudy(currentStudy);
        setTranslations(savedTranslations);
        setDrafts(savedDrafts);
        setReviews(savedReviews);
      })
      .catch((err: unknown) => {
        if (active) workflowError(err, setLoadError);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [base, request, workflowError, retry]);

  /** Insert or replace an artifact in the appropriate local list. */
  function updateArtifact(artifact: Artifact) {
    /** Replace a matching artifact or append it if not yet present. */
    const update = (current: Artifact[]) => {
      const exists = current.some((item) => item.id === artifact.id);
      return exists
        ? current.map((item) => (item.id === artifact.id ? artifact : item))
        : [...current, artifact];
    };
    if (artifact.kind === "draft") setDrafts(update);
    else setTranslations(update);
  }

  /** Run a workflow action with shared busy state and notifications. */
  async function run(action: () => Promise<void>, success: string) {
    setBusy(true);
    try {
      await action();
      notify(success);
    } catch (err) {
      onError(err, showError);
    } finally {
      setBusy(false);
    }
  }

  /** Check study and consent prerequisites and confirm external processing. */
  function confirmProvider(name: string) {
    if (!study) {
      showError("Save study settings before requesting provider processing.");
      return false;
    }
    if (consent !== "obtained" && !override) {
      notify(
        "Consent is not obtained. An explicit override is required if the configured policy allows it.",
        "warning",
      );
      return false;
    }
    return window.confirm(
      `Send the selected text${name === "OpenAI" ? " and study context" : ""} to ${name}? ` +
        "The text may contain identifiers. For real data, applicable consent, provider terms, region, and institutional approvals must be confirmed. " +
        (consent === "obtained"
          ? ""
          : `Consent is ${consent}; this override is not consent or approval. `) +
        "Continue?",
    );
  }

  /** Request a translation of the selected message or approved draft. */
  function generateTranslation() {
    if (!study || (sourceKind === "message" ? !message : !draftVersionId)) {
      showError("Select a source and save study settings before translating.");
      return;
    }
    if (!confirmProvider("DeepL")) return;
    void run(async () => {
      try {
        const sourceDraft = drafts.find(
          (item) => latest(item).id === draftVersionId,
        );
        const artifact = await request<Artifact>(
          `${base}/translations`,
          {
            method: "POST",
            body: JSON.stringify({
              study_revision_id:
                sourceKind === "draft"
                  ? sourceDraft?.study_revision_id
                  : study.revision_id,
              ...(sourceKind === "message"
                ? { message_id: message?.id }
                : { draft_version_id: draftVersionId }),
              source_language: sourceLanguage,
              target_language: sourceLanguage === "fr" ? "en" : "fr",
              confirmed: true,
              override,
            }),
          },
          csrf,
        );
        updateArtifact(artifact);
        setTranslationModal(null);
      } finally {
        setOverride(false);
      }
    }, "Translation saved as a draft for review.");
  }

  /** Request a response suggestion using the selected messages and study. */
  function generateDraft() {
    if (!study || selectedMessages.length === 0) {
      showError(
        "Select at least one message and save study settings before generating a draft.",
      );
      return;
    }
    if (!confirmProvider("OpenAI")) return;
    void run(async () => {
      try {
        const artifact = await request<Artifact>(
          `${base}/drafts`,
          {
            method: "POST",
            body: JSON.stringify({
              study_revision_id: study.revision_id,
              message_ids: [...selectedMessages]
                .sort((a, b) => {
                  const time =
                    a.created_at < b.created_at
                      ? -1
                      : a.created_at > b.created_at
                        ? 1
                        : 0;
                  if (time) return time;
                  const sequence =
                    (a.source_sequence ?? -1) - (b.source_sequence ?? -1);
                  return sequence || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
                })
                .map((item) => item.id),
              confirmed: true,
              override,
            }),
          },
          csrf,
        );
        updateArtifact(artifact);
        setSelectedDraftId(artifact.id);
        setDraftModal(false);
      } finally {
        setOverride(false);
      }
    }, "Generated suggestion saved for review. It has not been translated or sent.");
  }

  /** Save a new draft, approved, or rejected artifact version. */
  function saveVersion(
    artifact: Artifact,
    text: string,
    status: Status,
    done: () => void,
  ) {
    if (
      status === "approved" &&
      !window.confirm(
        "Approve this exact text? Approval creates a new version.",
      )
    )
      return;
    void run(async () => {
      const kind = artifact.kind === "draft" ? "drafts" : "translations";
      const saved = await request<Artifact>(
        `${base}/${kind}/${encodeURIComponent(artifact.id)}/versions`,
        {
          method: "POST",
          body: JSON.stringify({
            base_version_id: latest(artifact).id,
            text,
            status,
          }),
        },
        csrf,
      );
      updateArtifact(saved);
      done();
    }, `New ${status} version saved.`);
  }

  /** Request a fresh translation of the artifact's original source. */
  function regenerate(artifact: Artifact, done: (text: string) => void) {
    if (!confirmProvider("DeepL")) return;
    void run(async () => {
      try {
        const saved = await request<Artifact>(
          `${base}/translations/${encodeURIComponent(artifact.id)}/regenerate`,
          {
            method: "POST",
            body: JSON.stringify({
              study_revision_id: artifact.study_revision_id,
              base_version_id: latest(artifact).id,
              confirmed: true,
              override,
            }),
          },
          csrf,
        );
        updateArtifact(saved);
        done(latest(saved).text);
      } finally {
        setOverride(false);
      }
    }, "New translation version saved for review.");
  }

  /** Record confirmed final text and its selected source versions. */
  function createReview() {
    if (!finalDraft || !frenchText.trim()) {
      showError("Select an approved draft and enter the final French text.");
      return;
    }

    if (
      !window.confirm(
        "Approve and record this exact French text for manual sending?",
      )
    )
      return;
    void run(async () => {
      const review = await request<
        Omit<FinalReview, "actions" | "conversation_link">
      >(
        `${base}/final-reviews`,
        {
          method: "POST",
          body: JSON.stringify({
            draft_version_id: finalDraft,
            translation_version_id: finalTranslation || null,
            participant_translation_version_id: participantTranslation || null,
            french_text: frenchText,
            confirmed: true,
          }),
        },
        csrf,
      );
      setReviews((current) => [
        ...current,
        { ...review, actions: [], conversation_link: null },
      ]);
      setSelectedReviewId(review.id);
      setFrenchText("");
      setFinalTranslation("");
      setParticipantTranslation("");
    }, "Final review recorded. No message was sent.");
  }

  /** Attach a confirmed final review to the conversation without sending it. */
  function attachReview(review: FinalReview) {
    if (
      !window.confirm(
        "Attach this immutable final review to the conversation? This does not create an original message or mark it sent.",
      )
    )
      return;
    void run(async () => {
      const link = await request<NonNullable<FinalReview["conversation_link"]>>(
        `${base}/final-reviews/${encodeURIComponent(review.id)}/conversation-link`,
        { method: "POST", body: JSON.stringify({ confirmed: true }) },
        csrf,
      );
      setReviews((current) =>
        current.map((item) =>
          item.id === review.id ? { ...item, conversation_link: link } : item,
        ),
      );
      onConversationChanged();
    }, "Final review attached to the conversation. No message was sent.");
  }

  const approvedDrafts = drafts.filter(
    (item) => latest(item).status === "approved",
  );
  const translatedDraftVersions = new Set(
    translations
      .filter((item) => item.source.type === "draft")
      .map((item) => item.source.draft_version_id),
  );
  const responseSources = drafts.flatMap((artifact) =>
    artifact.versions
      .filter(
        (version) =>
          (version.id === latest(artifact).id &&
            version.status === "approved") ||
          translatedDraftVersions.has(version.id),
      )
      .map((version) => ({
        artifact,
        version,
        current: version.id === latest(artifact).id,
      })),
  );
  const responseSource = responseSources.find(
    (item) => item.version.id === draftVersionId,
  );
  const approvedPanelVersion =
    stage === 1
      ? selectedDraft && latest(selectedDraft).status === "approved"
        ? latest(selectedDraft)
        : null
      : responseSource?.current && responseSource.version.status === "approved"
        ? responseSource.version
        : null;
  /** Confirm and clear unsaved final-review selections and text. */
  function clearFinalInputs() {
    if (
      (frenchText ||
        finalDraft ||
        finalTranslation ||
        participantTranslation) &&
      !window.confirm(
        "Clear the unsaved final-review inputs? Saved reviews will not be changed.",
      )
    )
      return;
    setFinalDraft("");
    setFinalTranslation("");
    setParticipantTranslation("");
    setFrenchText("");
  }
  const visibleDrafts = drafts
    .filter((item) =>
      latest(item).text.toLocaleLowerCase().includes(filterText),
    )
    .slice()
    .reverse();
  const visibleResponses = responseSources
    .filter((item) =>
      item.version.text.toLocaleLowerCase().includes(filterText),
    )
    .slice()
    .reverse();
  const visibleReviews = reviews
    .filter((item) => item.french_text.toLocaleLowerCase().includes(filterText))
    .slice()
    .reverse();
  const matchingTranslations = translations.filter(
    (item) =>
      latest(item).status === "approved" &&
      item.source.type === "draft" &&
      item.source.draft_version_id === finalDraft &&
      item.source.target_language === "fr",
  );
  const chosenDraft = approvedDrafts.find(
    (item) => latest(item).id === finalDraft,
  );
  const sourceMessageIds = new Set(
    chosenDraft?.source.messages?.map((message) => message.id) ?? [],
  );
  const englishTranslations = translations.filter(
    (item) =>
      latest(item).status === "approved" &&
      item.source.type === "message" &&
      item.source.target_language === "en" &&
      !!item.source.message &&
      sourceMessageIds.has(item.source.message.id),
  );
  return (
    <section className="live-wf" aria-labelledby="workflow-heading">
      <header className="live-wf-header">
        <div>
          <p className="workspace-kicker">REVIEW WORKSPACE</p>
          <h2 id="workflow-heading">Translation &amp; drafting</h2>
        </div>
        <button
          type="button"
          className="button-secondary"
          onClick={onOpenProviderSettings}
        >
          <Settings aria-hidden="true" />
          Provider settings
        </button>
      </header>
      <nav
        ref={stageNav}
        className="live-wf-stages"
        aria-label="Translation and drafting stages"
      >
        <ol>
          {STAGES.map((label, index) => {
            const Icon = STAGE_ICONS[index];
            return (
              <li key={label}>
                <button
                  type="button"
                  className={index === stage ? "active" : ""}
                  aria-current={index === stage ? "step" : undefined}
                  onClick={() => setStage(index)}
                >
                  <span className="stage-number">{index + 1}</span>{" "}
                  <Icon aria-hidden="true" />
                  {label}
                </button>
              </li>
            );
          })}
        </ol>
      </nav>
      {loading ? (
        <p className="live-wf-load" role="status">
          Loading workflow…
        </p>
      ) : loadError ? (
        <div className="live-wf-load">
          <p>Workflow could not be loaded.</p>
          <button type="button" onClick={() => setRetry((n) => n + 1)}>
            <RefreshCw aria-hidden="true" />
            Retry
          </button>
        </div>
      ) : (
        <div className="live-wf-body">
          <aside
            hidden={!listOpen}
            className="live-wf-list"
            aria-label={
              stage === 0
                ? "Original messages"
                : stage === 1
                  ? "Response drafts"
                  : stage === 2
                    ? "Response draft versions"
                    : "Final reviews"
            }
          >
            <button
              type="button"
              className="workspace-icon-button live-wf-list-close"
              aria-label="Close workflow list"
              onClick={closeList}
            >
              <X aria-hidden="true" />
            </button>
            <div className="live-wf-message-column" hidden={stage !== 0}>
              <WorkflowMessages
                participantId={participantId}
                selectedId={message?.id ?? null}
                focusMessage={translationTarget?.message ?? null}
                request={request}
                onError={workflowError}
                onSelect={(chosen) => {
                  setMessage(chosen);
                  selectFromList();
                }}
              />
            </div>
            {stage !== 0 && (
              <>
                <div className="live-wf-list-heading">
                  <p className="workspace-kicker">REVIEW WORKSPACE</p>
                  <h3>
                    {stage === 1
                      ? "Response drafts"
                      : stage === 2
                        ? "Response draft versions"
                        : "Final reviews"}
                  </h3>
                </div>
                <div className="live-wf-search">
                  <Search aria-hidden="true" />
                  <label
                    className="visually-hidden"
                    htmlFor="workflow-artifact-search"
                  >
                    Search {stage === 3 ? "final reviews" : "response drafts"}
                  </label>
                  <input
                    id="workflow-artifact-search"
                    type="search"
                    placeholder="Search text"
                    value={artifactQuery}
                    onChange={(event) => setArtifactQuery(event.target.value)}
                  />
                </div>
                <div
                  className="live-wf-list-scroll"
                  tabIndex={0}
                  aria-label="Workflow record list"
                >
                  <ul>
                    {stage === 3 ? (
                      <>
                        {visibleReviews.map((item) => (
                          <li key={item.id}>
                            <button
                              type="button"
                              disabled={busy}
                              className={
                                selectedReviewId === item.id ? "selected" : ""
                              }
                              aria-pressed={selectedReviewId === item.id}
                              onClick={() => {
                                setSelectedReviewId(item.id);
                                selectFromList();
                              }}
                            >
                              <strong>Final review</strong>
                              <span className="live-wf-snippet">
                                {item.french_text}
                              </span>
                              <small>
                                {date(item.created_at)} · {item.actions.length}{" "}
                                actions
                              </small>
                            </button>
                          </li>
                        ))}
                      </>
                    ) : stage === 2 ? (
                      visibleResponses.map(({ artifact, version, current }) => (
                        <li key={version.id}>
                          <button
                            type="button"
                            className={
                              draftVersionId === version.id ? "selected" : ""
                            }
                            aria-pressed={draftVersionId === version.id}
                            onClick={() => {
                              setDraftVersionId(version.id);
                              selectFromList();
                            }}
                          >
                            <strong>Response draft</strong>
                            <span className="live-wf-snippet">
                              {version.text}
                            </span>
                            <small>
                              Version {version.version} · {version.status}
                              {!current ? " · Superseded" : ""} ·{" "}
                              {artifact.source.messages?.length ?? 0} excerpts
                            </small>
                          </button>
                        </li>
                      ))
                    ) : (
                      visibleDrafts.map((item) => (
                        <li key={item.id}>
                          <button
                            type="button"
                            className={
                              selectedDraft?.id === item.id ? "selected" : ""
                            }
                            aria-pressed={selectedDraft?.id === item.id}
                            onClick={() => {
                              setSelectedDraftId(item.id);
                              selectFromList();
                            }}
                          >
                            <strong>Response draft</strong>
                            <span className="live-wf-snippet">
                              {latest(item).text}
                            </span>
                            <small>
                              Version {latest(item).version} ·{" "}
                              {latest(item).status}
                            </small>
                          </button>
                        </li>
                      ))
                    )}
                  </ul>
                  {(stage === 3
                    ? visibleReviews
                    : stage === 2
                      ? visibleResponses
                      : visibleDrafts
                  ).length === 0 && (
                    <p>
                      {filterText ? "No matching records." : "No records yet."}
                    </p>
                  )}
                </div>
              </>
            )}
          </aside>
          <div className="live-wf-main">
            <div className="live-wf-detail-header">
              <div>
                <p className="workspace-kicker">STEP {stage + 1}</p>
                <h3>{STAGES[stage]}</h3>
              </div>
              <div className="live-wf-header-actions">
                {study && (
                  <span className="live-wf-study">
                    Study revision {study.revision}
                  </span>
                )}
                <button
                  ref={listToggle}
                  type="button"
                  className="button-secondary"
                  aria-expanded={listOpen}
                  onClick={() => setListOpen((open) => !open)}
                >
                  <List aria-hidden="true" />
                  {listOpen ? "Hide list" : "Show list"}
                </button>
                <button
                  type="button"
                  disabled={
                    busy ||
                    (stage === 0 && !message) ||
                    (stage === 2 &&
                      !approvedDrafts.some(
                        (item) => latest(item).id === draftVersionId,
                      ))
                  }
                  onClick={() => {
                    if (stage === 0) setTranslationModal("message");
                    else if (stage === 1) setDraftModal(true);
                    else if (stage === 2) setTranslationModal("draft");
                    else setSelectedReviewId("");
                  }}
                >
                  <Plus aria-hidden="true" />
                  {stage === 0
                    ? "New translation"
                    : stage === 1
                      ? "New response draft"
                      : stage === 2
                        ? "New response translation"
                        : "New final review"}
                </button>
                {(stage === 1 || stage === 2) && (
                  <button
                    ref={approvedToggle}
                    type="button"
                    className="button-secondary live-wf-panel-toggle"
                    aria-expanded={approvedPanelOpen}
                    aria-label={
                      approvedPanelOpen
                        ? "Hide approved draft"
                        : "Show approved draft"
                    }
                    onClick={() => setApprovedPanelOpen((open) => !open)}
                  >
                    <FileCheck aria-hidden="true" />
                    <span>
                      {approvedPanelOpen
                        ? "Hide approved draft"
                        : "Show approved draft"}
                    </span>
                  </button>
                )}
              </div>
            </div>
            {(!study || consent !== "obtained") && (
              <div
                className="live-wf-banners"
                aria-label="Workflow safety notices"
              >
                {!study && (
                  <p className="warning" role="status">
                    No study is defined. Save study settings before using a
                    provider.
                  </p>
                )}
                {consent !== "obtained" && (
                  <label className="warning">
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={override}
                      onChange={(event) => setOverride(event.target.checked)}
                    />
                    Consent: {consentLabel(consent)}. Override for this request
                    only, if permitted. This is not consent or approval.
                  </label>
                )}
              </div>
            )}
            <div className="live-wf-detail-body">
              <div
                className="live-wf-scroll"
                tabIndex={0}
                aria-label={`${STAGES[stage]} workspace`}
              >
                <div hidden={stage !== 0}>
                  {!message && <p>Choose an original message from the list.</p>}
                  {message &&
                    translations.filter(
                      (artifact) =>
                        artifact.source.type === "message" &&
                        artifact.source.message?.id === message.id,
                    ).length === 0 && (
                      <p>No translations for this message yet.</p>
                    )}
                  {translations
                    .filter(
                      (artifact) =>
                        artifact.source.type === "message" &&
                        artifact.source.message?.id === message?.id,
                    )
                    .slice()
                    .reverse()
                    .map((artifact) => (
                      <ArtifactEditor
                        key={artifact.id}
                        artifact={artifact}
                        disabled={busy}
                        text={edits[artifact.id] ?? latest(artifact).text}
                        onEdit={(text) => editArtifact(artifact, text)}
                        onSave={saveVersion}
                        onRegenerate={regenerate}
                      />
                    ))}
                </div>
                <div hidden={stage !== 1}>
                  {drafts.length === 0 && <p>No response drafts yet.</p>}
                  {selectedDraft && (
                    <ArtifactEditor
                      key={selectedDraft.id}
                      artifact={selectedDraft}
                      disabled={busy}
                      text={
                        edits[selectedDraft.id] ?? latest(selectedDraft).text
                      }
                      onEdit={(text) => editArtifact(selectedDraft, text)}
                      onSave={saveVersion}
                    />
                  )}
                </div>
                <div hidden={stage !== 2}>
                  <label htmlFor="workflow-draft-source">
                    Response draft version
                  </label>
                  <select
                    id="workflow-draft-source"
                    value={draftVersionId}
                    onChange={(event) => setDraftVersionId(event.target.value)}
                  >
                    <option value="">Select a draft version</option>
                    {responseSources.map(({ version, current }) => (
                      <option key={version.id} value={version.id}>
                        {version.text.slice(0, 80)} · v{version.version}
                        {!current ? " · Superseded" : ""}
                      </option>
                    ))}
                  </select>
                  {responseSource &&
                    (!responseSource.current ||
                      responseSource.version.status !== "approved") && (
                      <p className="warning">
                        Historical response translations remain available for
                        review. Select a current approved draft to request a new
                        translation or use it in final review.
                      </p>
                    )}
                  {translations.filter(
                    (artifact) =>
                      artifact.source.type === "draft" &&
                      artifact.source.draft_version_id === draftVersionId,
                  ).length === 0 && (
                    <p>No translations for this response yet.</p>
                  )}
                  {translations
                    .filter(
                      (artifact) =>
                        artifact.source.type === "draft" &&
                        artifact.source.draft_version_id === draftVersionId,
                    )
                    .slice()
                    .reverse()
                    .map((artifact) => (
                      <ArtifactEditor
                        key={artifact.id}
                        artifact={artifact}
                        disabled={busy}
                        text={edits[artifact.id] ?? latest(artifact).text}
                        onEdit={(text) => editArtifact(artifact, text)}
                        onSave={saveVersion}
                        onRegenerate={regenerate}
                      />
                    ))}
                </div>
                <div hidden={stage !== 3}>
                  <div hidden={!!selectedReview}>
                    <p>
                      Review and approve the exact French text before copying
                      it. Selecting a translation records its provenance; you
                      may also enter the French text manually.
                    </p>
                    <div className="form-stack">
                      <label htmlFor="final-draft">Approved draft</label>
                      <div className="live-wf-field">
                        <select
                          id="final-draft"
                          disabled={busy}
                          value={finalDraft}
                          onChange={(event) => {
                            setFinalDraft(event.target.value);
                            setFinalTranslation("");
                            setParticipantTranslation("");
                          }}
                        >
                          <option value="">Select an approved draft</option>
                          {approvedDrafts.map((item) => (
                            <option key={item.id} value={latest(item).id}>
                              {latest(item).text.slice(0, 100)}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="button-secondary"
                          aria-label="Clear draft selection"
                          title="Clear draft selection"
                          disabled={busy || !finalDraft}
                          onClick={() => {
                            setFinalDraft("");
                            setParticipantTranslation("");
                            setFinalTranslation("");
                          }}
                        >
                          <X aria-hidden="true" />
                        </button>
                      </div>
                      <label htmlFor="participant-translation">
                        Approved English translation of source message{" "}
                        <span className="optional">(optional)</span>
                      </label>
                      <div className="live-wf-field">
                        <select
                          id="participant-translation"
                          disabled={busy}
                          value={participantTranslation}
                          onChange={(event) =>
                            setParticipantTranslation(event.target.value)
                          }
                        >
                          <option value="">
                            No linked English translation
                          </option>
                          {englishTranslations.map((item) => (
                            <option key={item.id} value={latest(item).id}>
                              {latest(item).text.slice(0, 100)}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="button-secondary"
                          aria-label="Clear English translation selection"
                          title="Clear English translation selection"
                          disabled={busy || !participantTranslation}
                          onClick={() => setParticipantTranslation("")}
                        >
                          <X aria-hidden="true" />
                        </button>
                      </div>
                      <label htmlFor="final-translation">
                        Approved French translation{" "}
                        <span className="optional">(optional)</span>
                      </label>
                      <div className="live-wf-field">
                        <select
                          id="final-translation"
                          disabled={busy}
                          value={finalTranslation}
                          onChange={(event) =>
                            setFinalTranslation(event.target.value)
                          }
                        >
                          <option value="">Manual French text</option>
                          {matchingTranslations.map((item) => (
                            <option key={item.id} value={latest(item).id}>
                              {latest(item).text.slice(0, 100)}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="button-secondary"
                          aria-label="Clear French translation selection"
                          title="Clear French translation selection"
                          disabled={busy || !finalTranslation}
                          onClick={() => setFinalTranslation("")}
                        >
                          <X aria-hidden="true" />
                        </button>
                      </div>
                      {finalTranslation && (
                        <button
                          type="button"
                          className="button-secondary"
                          onClick={() => {
                            const selected = matchingTranslations.find(
                              (item) => latest(item).id === finalTranslation,
                            );
                            if (
                              selected &&
                              (!frenchText ||
                                window.confirm(
                                  "Replace the current French text with the selected translation?",
                                ))
                            )
                              setFrenchText(latest(selected).text);
                          }}
                        >
                          <Check aria-hidden="true" />
                          Use selected translation text
                        </button>
                      )}
                      <label htmlFor="final-french">Final French text</label>
                      <div className="live-wf-field">
                        <textarea
                          id="final-french"
                          disabled={busy}
                          rows={5}
                          maxLength={100000}
                          value={frenchText}
                          onChange={(event) =>
                            setFrenchText(event.target.value)
                          }
                        />
                        <button
                          type="button"
                          className="button-secondary"
                          aria-label="Clear French text"
                          title="Clear French text"
                          disabled={busy || !frenchText}
                          onClick={() => {
                            if (
                              window.confirm(
                                "Clear the unsaved French text? Saved reviews will not be changed.",
                              )
                            )
                              setFrenchText("");
                          }}
                        >
                          <X aria-hidden="true" />
                        </button>
                      </div>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={createReview}
                      >
                        <FileCheck aria-hidden="true" />
                        Approve final French text
                      </button>
                      <button
                        type="button"
                        className="button-secondary"
                        disabled={busy}
                        onClick={clearFinalInputs}
                      >
                        <X aria-hidden="true" />
                        Clear all inputs
                      </button>
                    </div>
                  </div>
                  {selectedReview ? (
                    <FinalReviewCard
                      key={selectedReview.id}
                      review={selectedReview}
                      base={base}
                      csrf={csrf}
                      request={request}
                      disabled={busy}
                      onBusy={setBusy}
                      onAttach={() => attachReview(selectedReview)}
                      onError={onError}
                      edit={
                        sendEdits[selectedReview.id] ?? { sentAt: "", note: "" }
                      }
                      onEdit={(edit) =>
                        setSendEdits((current) => ({
                          ...current,
                          [selectedReview.id]: edit,
                        }))
                      }
                      onRecorded={(action) => {
                        const review = selectedReview;
                        setReviews((current) =>
                          current.map((item) =>
                            item.id === review.id
                              ? { ...item, actions: [...item.actions, action] }
                              : item,
                          ),
                        );
                      }}
                    />
                  ) : (
                    <p>
                      Choose a recorded final review from the list to copy or
                      record a manual send.
                    </p>
                  )}
                </div>
              </div>
              {(stage === 1 || stage === 2) && approvedPanelOpen && (
                <aside
                  className="live-wf-approved"
                  aria-label="Immutable approved draft"
                >
                  <div className="live-wf-section-heading">
                    <h4>Immutable approved draft</h4>
                    <button
                      type="button"
                      className="workspace-icon-button"
                      aria-label="Close approved draft panel"
                      onClick={() => {
                        setApprovedPanelOpen(false);
                        approvedToggle.current?.focus();
                      }}
                    >
                      <X aria-hidden="true" />
                    </button>
                  </div>
                  {approvedPanelVersion ? (
                    <>
                      <p className="metadata">
                        Version {approvedPanelVersion.version} · Approved ·{" "}
                        {date(approvedPanelVersion.created_at)}
                      </p>
                      <p className="original-text">
                        {approvedPanelVersion.text}
                      </p>
                    </>
                  ) : (
                    <p>
                      No current approved draft is active. Select a current
                      approved draft to view its immutable text.
                    </p>
                  )}
                </aside>
              )}
            </div>
          </div>
        </div>
      )}
      <div className="live-wf-footer">
        <button
          type="button"
          className="button-secondary"
          disabled={stage === 0}
          onClick={() => setStage((current) => current - 1)}
        >
          <ChevronLeft aria-hidden="true" />
          Previous stage
        </button>
        <span>
          Step {stage + 1} of {STAGES.length}
        </span>
        <button
          type="button"
          className="button-secondary"
          disabled={stage === STAGES.length - 1}
          onClick={() => setStage((current) => current + 1)}
        >
          Next stage
          <ChevronRight aria-hidden="true" />
        </button>
      </div>
      {translationModal && (
        <WorkflowDialog
          busy={busy}
          headingId="translation-request-heading"
          onClose={() => setTranslationModal(null)}
        >
          <h2 id="translation-request-heading">
            {translationModal === "draft"
              ? "New response translation"
              : "New message translation"}
          </h2>
          <p className="warning">
            Selected original text is sent to DeepL only after you explicitly
            confirm. Consent, provider terms and institutional approvals are
            required for real data.
          </p>
          <div className="live-wf-original">
            <span>
              {translationModal === "draft"
                ? "APPROVED RESPONSE DRAFT"
                : "ORIGINAL MESSAGE"}
            </span>
            <p>
              {translationModal === "draft"
                ? drafts
                    .find((item) => latest(item).id === draftVersionId)
                    ?.versions.at(-1)?.text
                : message?.original_text}
            </p>
          </div>
          <label htmlFor="workflow-language">Source language</label>
          <select
            id="workflow-language"
            disabled={busy}
            value={sourceLanguage}
            onChange={(event) => {
              const language = event.target.value === "en" ? "en" : "fr";
              if (translationModal === "draft") setDraftLanguage(language);
              else setMessageLanguage(language);
            }}
          >
            <option value="fr">French → English</option>
            <option value="en">English → French</option>
          </select>
          {consent !== "obtained" && (
            <label className="warning">
              <input
                type="checkbox"
                disabled={busy}
                checked={override}
                onChange={(event) => setOverride(event.target.checked)}
              />
              Explicitly override the {consentLabel(consent)} consent warning
              for this request, if provider policy permits. This is not consent.
            </label>
          )}
          <div className="form-actions">
            <button type="button" disabled={busy} onClick={generateTranslation}>
              <Languages aria-hidden="true" />
              {busy ? "Processing…" : "Request translation"}
            </button>
            <button
              type="button"
              className="button-secondary"
              disabled={busy}
              onClick={() => setTranslationModal(null)}
            >
              <X aria-hidden="true" />
              Cancel
            </button>
          </div>
        </WorkflowDialog>
      )}
      {draftModal && (
        <WorkflowDialog
          busy={busy}
          headingId="draft-request-heading"
          onClose={() => setDraftModal(false)}
        >
          <h2 id="draft-request-heading">New response draft</h2>
          <p className="warning">
            Selected original text and the current study context are sent to
            OpenAI only after explicit confirmation. Consent, provider terms and
            institutional approvals are required for real data.
          </p>
          <p>{selectedMessages.length} conversation excerpts selected.</p>
          <details>
            <summary>Selected excerpts</summary>
            {selectedMessages.map((item) => (
              <p className="original-text" key={item.id}>
                <strong>{item.sender}: </strong>
                {item.original_text}
              </p>
            ))}
          </details>
          {consent !== "obtained" && (
            <label className="warning">
              <input
                type="checkbox"
                disabled={busy}
                checked={override}
                onChange={(event) => setOverride(event.target.checked)}
              />
              Explicitly override the {consentLabel(consent)} consent warning
              for this request only. This is not consent or approval.
            </label>
          )}
          <button
            type="button"
            className="button-secondary"
            disabled={busy}
            onClick={() => setPicker(true)}
          >
            <MessageSquareText aria-hidden="true" />
            Choose conversation excerpts
          </button>
          <div className="form-actions">
            <button type="button" disabled={busy} onClick={generateDraft}>
              <Sparkles aria-hidden="true" />
              {busy ? "Processing…" : "Request draft"}
            </button>
            <button
              type="button"
              className="button-secondary"
              disabled={busy}
              onClick={() => setDraftModal(false)}
            >
              <X aria-hidden="true" />
              Cancel
            </button>
          </div>
        </WorkflowDialog>
      )}
      {picker && (
        <MessagePicker
          participantId={participantId}
          title="Choose conversation excerpts"
          multiple
          selected={selectedMessages}
          onError={onError}
          onCancel={() => setPicker(false)}
          onApply={(chosen) => {
            setSelectedMessages(chosen);
            setPicker(false);
          }}
        />
      )}
    </section>
  );
}

/** Render a consent status without underscore separators. */
function consentLabel(consent: string) {
  return consent.replaceAll("_", " ");
}

/** Present a workflow modal that cannot close during an operation. */
function WorkflowDialog({
  busy,
  headingId,
  onClose,
  children,
}: {
  busy: boolean;
  headingId: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  /** Close the modal only when it is not busy. */
  function close() {
    if (!busy) {
      dialog.current?.close();
      onClose();
    }
  }
  return (
    <dialog
      ref={dialog}
      className="import-modal live-wf-modal"
      aria-labelledby={headingId}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          close();
        }
      }}
    >
      {children}
    </dialog>
  );
}

/** Show an artifact's source, editable current version, and version history. */
function ArtifactEditor({
  artifact,
  disabled,
  text,
  onEdit,
  onSave,
  onRegenerate,
}: {
  artifact: Artifact;
  disabled: boolean;
  text: string;
  onEdit: (text: string) => void;
  onSave: (
    artifact: Artifact,
    text: string,
    status: Status,
    done: () => void,
  ) => void;
  onRegenerate?: (artifact: Artifact, done: (text: string) => void) => void;
}) {
  const current = latest(artifact);
  return (
    <article className="workflow-card">
      <div className="live-wf-card-heading">
        <h4>
          {artifact.kind === "draft"
            ? `Draft version ${current.version}`
            : "Translation"}
          {artifact.source.source_language && artifact.source.target_language
            ? ` · ${artifact.source.source_language} → ${artifact.source.target_language}`
            : ""}
        </h4>
        <span className={`live-wf-status ${current.status}`}>
          {current.status}
        </span>
      </div>
      <p className="metadata">
        {artifact.provider} · {artifact.model} · Study revision ID{" "}
        {artifact.study_revision_id} · Version {current.version} ·{" "}
        {current.status}
      </p>
      {artifact.source.message && (
        <details>
          <summary>Immutable original message</summary>
          <p className="original-text">
            {artifact.source.message.original_text}
          </p>
        </details>
      )}
      {artifact.source.text && (
        <details>
          <summary>Immutable source draft</summary>
          <p className="original-text">{artifact.source.text}</p>
        </details>
      )}
      {artifact.source.messages && (
        <details>
          <summary>Source excerpts ({artifact.source.messages.length})</summary>
          {artifact.source.messages.map((message) => (
            <p className="original-text" key={message.id}>
              <strong>{message.sender}: </strong>
              {message.original_text}
            </p>
          ))}
        </details>
      )}
      {current.metadata.rationale && (
        <p>
          <strong>Rationale:</strong> {current.metadata.rationale}
        </p>
      )}
      {current.metadata.tags && (
        <p>
          <strong>Suggested tags:</strong> {current.metadata.tags.join(", ")}
        </p>
      )}
      {current.metadata.uncertainty && (
        <p>
          <strong>Uncertainty:</strong> {current.metadata.uncertainty}
        </p>
      )}
      {current.metadata.missing_context && (
        <p>
          <strong>Missing context:</strong> {current.metadata.missing_context}
        </p>
      )}
      <label htmlFor={`edit-${artifact.id}`}>Editable {artifact.kind}</label>
      <textarea
        id={`edit-${artifact.id}`}
        rows={3}
        maxLength={100000}
        disabled={disabled}
        value={text}
        onChange={(event) => onEdit(event.target.value)}
      />
      {text !== current.text && (
        <p className="metadata">
          Unsaved edit. The status describes the saved version, not this edit.
        </p>
      )}
      <div className="form-actions">
        {(["draft", "approved", "rejected"] as Status[]).map((status) => (
          <button
            key={status}
            type="button"
            className={status === "approved" ? "" : "button-secondary"}
            disabled={disabled || !text.trim()}
            onClick={() => onSave(artifact, text, status, () => onEdit(text))}
          >
            {status === "draft" ? (
              <Save aria-hidden="true" />
            ) : status === "approved" ? (
              <Check aria-hidden="true" />
            ) : (
              <X aria-hidden="true" />
            )}
            {status === "draft"
              ? "Save edit"
              : status === "approved"
                ? "Approve"
                : "Reject"}
          </button>
        ))}
        {onRegenerate && (
          <button
            type="button"
            className="button-secondary"
            disabled={disabled || text !== current.text}
            onClick={() => onRegenerate(artifact, onEdit)}
          >
            <RefreshCw aria-hidden="true" />
            {artifact.source.type === "draft"
              ? "Re-translate source draft"
              : "Re-translate original"}
          </button>
        )}
      </div>
      {onRegenerate && text !== current.text && (
        <p className="metadata">Save the edit before re-translating.</p>
      )}
      <details>
        <summary>Version history ({artifact.versions.length})</summary>
        {artifact.versions
          .slice()
          .reverse()
          .map((version) => (
            <div key={version.id} className="live-wf-original">
              <span>
                Version {version.version} · {version.status} ·{" "}
                {date(version.created_at)}
              </span>
              <p className="original-text">{version.text}</p>
            </div>
          ))}
      </details>
    </article>
  );
}

/** Display a final review and controls for attachment, copying, and manual send records. */
function FinalReviewCard({
  review,
  base,
  csrf,
  request,
  disabled,
  onBusy,
  onError,
  edit,
  onEdit,
  onRecorded,
  onAttach,
}: {
  review: FinalReview;
  base: string;
  csrf: string;
  request: Request;
  disabled: boolean;
  onBusy: (busy: boolean) => void;
  onError: ErrorHandler;
  edit: { sentAt: string; note: string };
  onEdit: (edit: { sentAt: string; note: string }) => void;
  onRecorded: (action: FinalReview["actions"][number]) => void;
  onAttach: () => void;
}) {
  const sentAt = edit.sentAt;
  const sendNote = edit.note;
  const [busy, setBusy] = useState(false);
  const notify = useToast();

  /** Confirm and record a copy or manual send; verify currency before copying. */
  async function record(action: "copied" | "sent") {
    if (disabled || busy) return;
    if (
      action === "sent" &&
      (!sentAt || Number.isNaN(new Date(sentAt).getTime()))
    ) {
      notify("Enter the date and time when the response was sent.", "error");
      return;
    }
    if (
      !window.confirm(
        action === "copied"
          ? "Copy this reviewed text to the clipboard?"
          : "Record this as manually sent in WhatsApp? This does not send anything.",
      )
    )
      return;
    setBusy(true);
    onBusy(true);
    let copied = false;
    try {
      if (action === "copied") {
        await request<{ current: boolean }>(
          `${base}/final-reviews/${encodeURIComponent(review.id)}/current`,
        );
        await navigator.clipboard.writeText(review.french_text);
        copied = true;
      }
      const saved = await request<FinalReview["actions"][number]>(
        `${base}/final-reviews/${encodeURIComponent(review.id)}/actions`,
        {
          method: "POST",
          body: JSON.stringify({
            action,
            confirmed: true,
            ...(action === "sent"
              ? {
                  sent_at: new Date(sentAt).toISOString(),
                  note: sendNote.trim() || null,
                }
              : {}),
          }),
        },
        csrf,
      );
      onRecorded(saved);
      notify(
        action === "copied" ? "Copied and recorded." : "Manual send recorded.",
      );
    } catch (err) {
      if (copied)
        notify(
          "Text was copied, but the copy action could not be recorded. Check the current approval and try again.",
          "error",
        );
      else onError(err, (message) => notify(message, "error"));
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }

  return (
    <article className="workflow-card">
      <button
        type="button"
        className="button-secondary"
        disabled={disabled || busy || !!review.conversation_link}
        onClick={onAttach}
      >
        <MessageSquareText aria-hidden="true" />
        {review.conversation_link
          ? "Attached to conversation"
          : "Attach to conversation"}
      </button>
      <p className="metadata">
        Approved {date(review.created_at)} · Draft version{" "}
        {review.draft_version_id}
        {review.translation_version_id
          ? ` · French translation version ${review.translation_version_id}`
          : " · Manual French"}
        {review.participant_translation_version_id
          ? ` · Source English translation version ${review.participant_translation_version_id}`
          : ""}
      </p>
      <p className="original-text">{review.french_text}</p>
      {review.actions.map((action) => (
        <div key={action.id}>
          <p className="metadata">
            {action.action === "sent"
              ? `Sent ${action.sent_at ? date(action.sent_at) : "time missing"}, recorded ${date(action.created_at)}`
              : `Copied ${date(action.created_at)}`}
          </p>
          {action.note && <p className="original-text">{action.note}</p>}
        </div>
      ))}
      <div className="form-stack">
        <button
          type="button"
          disabled={disabled || busy}
          onClick={() => void record("copied")}
        >
          <Clipboard aria-hidden="true" />
          Copy reviewed text
        </button>
        <label htmlFor={`sent-${review.id}`}>
          When was it sent? <span className="optional">(local time)</span>
        </label>
        <input
          id={`sent-${review.id}`}
          type="datetime-local"
          disabled={disabled || busy}
          value={sentAt}
          onChange={(event) => onEdit({ ...edit, sentAt: event.target.value })}
        />
        <label htmlFor={`send-note-${review.id}`}>
          Send error or follow-up note{" "}
          <span className="optional">(optional)</span>
        </label>
        <textarea
          id={`send-note-${review.id}`}
          rows={2}
          maxLength={10000}
          disabled={disabled || busy}
          value={sendNote}
          onChange={(event) => onEdit({ ...edit, note: event.target.value })}
        />
        <button
          type="button"
          className="button-secondary"
          disabled={disabled || busy}
          onClick={() => void record("sent")}
        >
          <Pencil aria-hidden="true" />
          Record manual send
        </button>
      </div>
    </article>
  );
}
