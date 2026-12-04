# Agent Development Plan

## Purpose

This plan defines how to implement the Remote Ethnography Research Workspace
described by [spec.md](/C:/Work/Personal/Faith/RemoteEthnography/agents/spec.md).

The implementation will use Python/FastAPI, React, a local-first deployment,
OpenAI, DeepL, and local media-processing tools. WhatsApp remains an external
manual workflow; the application must never send WhatsApp messages.

## Confirmed Decisions

- Deployment: local or self-hosted, initially localhost-only
- MVP: WhatsApp text paste and text export import
- AI provider: OpenAI
- Translation provider: DeepL
- Authentication: local account with password
- Login: persistent browser session with configurable idle timeout, defaulting
  to 10 minutes and maximum session age defaulting to 30 days
- Backups: application-managed encrypted backups
- Backup key recovery: researcher-managed password manager
- Stack: Python/FastAPI and React
- Database: SQLite
- Packaging: Docker Compose with persistent local storage
- Local database and media storage: no encryption required
- Audio: local/on-premise transcription
- Media:
  - Audio transcription
  - Image attachment and description
  - Video attachment and full local video analysis
  - Analysis is optional and explicitly requested per attachment
- Exports: Word, PDF, and plain text
- Export media: embed images where possible and include all original media as
  companion files; include provenance and references in the documents
- Export approved versions and final sent responses, excluding unapproved and
  rejected versions
- Package one export document per selected participant
- Participant deletion is permanently applied after a verified complete archive
  and typed confirmation; this supersedes the earlier soft-delete-first decision
  for participants. Keep existing backups and exports and warn the researcher
  to manage or destroy those copies separately.
- Apply a new backup passphrase to future backups only; retain the old passphrase
  for existing backups. Provide a separate researcher-managed recovery key.
- Store image, audio, and video originals with a configurable per-file size limit
  defaulting to 250 MiB; defer local analysis model selection.
- Retention: retain all data by default until the researcher explicitly deletes it
- External-provider consent: warning plus configurable researcher override
- Withdrawal: flag the participant as withdrawn and retain existing records;
  external-provider actions may proceed only after a warning and explicit
  researcher override, which does not establish consent or institutional approval
- Original preservation: preserve originals whenever they are available

## Working Assumptions

1. This is initially a single-researcher, single-study system.
2. The MVP processes French and English, with French as the participant-facing
   response language.
3. OpenAI receives no participant data unless the researcher explicitly initiates
   an AI action and the configured consent policy allows processing.
4. DeepL follows the same explicit-provider and override model.
5. Original text and media remain unchanged after import or upload.
6. AI translations, summaries, descriptions, transcripts, and drafts are
   separate versioned artifacts.
7. Local media processing is preferable, but provider fallbacks may be configured
   later.
8. A copy of an original is retained for text imports and uploaded media.
9. Sensitive participant content is excluded from application logs.
10. “Full local video analysis” means local transcription plus extractable
    metadata, frames, and scene/audio descriptions. It does not mean guaranteed
    semantic or ethnographic interpretation.

## Implementation Agents

Use small specialized agents, with a coordinator controlling scope and shared
contracts.

### 1. Architecture Agent

Responsibilities:

- Define the FastAPI service structure.
- Define React feature boundaries.
- Design SQLite and media storage for the MVP without requiring local encryption.
- Define media storage and backup layouts.
- Define API authentication and session behavior.
- Define provider adapters and local media adapters.
- Produce architecture and threat-model records.

Deliverables:

- System architecture
- Database schema
- API contract
- Provider interface
- Storage layout
- Security controls

### 2. Domain and Data Agent

Responsibilities:

- Implement Study, Participant, ConversationMessage, MediaAttachment,
  Translation, ResearchContextRevision, ResponseDraft, ResponseApproval,
  SentResponse, Transcript, ResearchNote, Tag, AuditEvent, and researcher models.
- Implement soft deletion and participant withdrawal.
- Implement source hashes and provenance.
- Implement versioned translations and drafts.
- Implement consent and retention settings.

Deliverables:

- Database migrations
- ORM models
- Repository services
- Domain validation
- Seed and test fixtures

### 3. Import and Provenance Agent

Responsibilities:

- Implement manual text entry.
- Implement WhatsApp `.txt` import.
- Preserve original imported text.
- Detect uncertain timestamps and sender sections.
- Prevent duplicate imports.
- Track source file, hash, import time, and sequence.
- Import media metadata and copies where available.

Deliverables:

- Paste workflow
- Import parser
- Duplicate detection
- Import preview
- Provenance tests
- Unsupported-format handling

### 4. Translation Agent

Responsibilities:

- Implement DeepL adapters.
- Implement French-to-English and English-to-French operations.
- Store source, target, provider, model, time, and versions.
- Prevent one approved translation from being overwritten.
- Surface provider errors and retry states.
- Require or warn about provider consent according to configuration.

Deliverables:

- Translation API
- Translation version UI
- Provider configuration
- Consent gate
- Retry behavior
- Translation tests

### 5. AI Draft Agent

Responsibilities:

- Implement OpenAI integration.
- Build research-context prompts.
- Retrieve only relevant conversation excerpts.
- Output labeled drafts with rationale, tags, uncertainty, and missing-context flags.
- Record prompt revision and source-message identifiers.
- Prevent unsupported participant facts.
- Support rejection, editing, regeneration, and comparison.

Deliverables:

- Draft API
- Prompt templates
- Research-context revision linkage
- Draft version UI
- Hallucination safeguards
- Provider audit records

### 6. Media Processing Agent

Responsibilities:

- Implement secure local upload and original retention.
- Generate SHA-256 hashes and media metadata.
- Extract or attach audio.
- Run local transcription.
- Generate local image descriptions.
- Extract video metadata and representative frames.
- Generate local scene, audio, and transcript summaries.
- Separate verified facts from AI-generated interpretations.
- Implement human verification and edits.
- Start analysis only when the researcher requests it; distinguish not requested
  from running, completed, and failed states.

Deliverables:

- Media storage service
- Audio transcription pipeline
- Image description pipeline
- Video processing pipeline
- Processing status and retry UI
- Media provenance tests

### 7. Review and Response Agent

Responsibilities:

- Implement participant conversation timeline.
- Implement the original, English, draft, and French review panels.
- Implement response approval.
- Implement clipboard copy confirmation.
- Implement sent-response recording.
- Prevent automatic message sending.
- Preserve message-to-message provenance.

Deliverables:

- Participant workspace
- Approval workflow
- Copy/send checklist
- Sent-message records
- Workflow tests

### 8. Search and Export Agent

Responsibilities:

- Implement participant and full-study search.
- Support text, date, status, tag, and participant filters.
- Generate Word, PDF, and plain-text exports.
- Preview exports before creation.
- Include originals, translations, edits, provenance, and export scope.
- Test that exports do not silently omit sensitive content.

Deliverables:

- Search API
- Search UI
- Word/PDF/text exporters
- Export preview
- Export tests

### 9. Security and Privacy Agent

Responsibilities:

- Implement password authentication and secure sessions.
- Implement persistent browser sessions with configurable idle and maximum ages.
- Implement CSRF protection, secure cookies, and logout.
- Encrypt backups; local database and media encryption is not required.
- Define provider consent warnings and overrides.
- Prevent sensitive values from appearing in logs.
- Implement configurable retention and deletion.
- Implement backup encryption and restore verification.

Deliverables:

- Authentication service
- Security headers
- Provider consent controls
- Retention service
- Encrypted backup service
- Security test suite

### 10. UX Agent

Responsibilities:

- Implement dashboard and participant workspace.
- Make drafts and AI-derived content visually distinct.
- Add clear copy, approval, send-confirmation, and consent states.
- Add accessibility and keyboard support.
- Implement responsive layout for a desktop-first local workflow.
- Use plain error messages and retry actions.

Deliverables:

- React component library
- Core screens
- Interaction states
- Accessibility tests
- Usability validation

### 11. Verification Agent

Responsibilities:

- Build unit, integration, and end-to-end test suites.
- Add backup and restore tests.
- Add import, translation, draft, and export fixtures.
- Verify no accidental external provider call.
- Verify original text and media are unchanged.
- Verify no automatic WhatsApp sending.
- Verify consent warning and override behavior.

Deliverables:

- Test suite
- CI-compatible commands
- Acceptance-test script
- Security and privacy checks

## Suggested Phase Plan

### Phase 0: Decisions and design spike

Deliverables:

- SQLite and media storage design
- Local deployment topology
- Threat model
- Provider API contracts
- Media processing runtime decision
- Consent and retention UX

Exit criteria:

- Architecture and schema reviewed
- Provider credentials can be configured, but no participant data is sent
- Local file storage, backup encryption, and recovery boundaries are explicit

### Phase 1: Core local workspace

Build:

- Authentication
- Study setup
- Participant CRUD
- Consent status
- Conversation timeline
- Manual paste
- Text-export import
- Original-text preservation
- Research notes and tags

Exit criteria:

- A participant can receive imported and pasted original messages
- Original text is unchanged and searchable
- No external provider is called

### Phase 2: Translation and research context

Build:

- Research-context revisions
- DeepL integration
- Translation versions
- Provider warnings and override
- English translation review
- French draft translation

Exit criteria:

- The researcher can translate, edit, approve, and compare translations
- Provider and consent settings are visible and auditable

### Phase 3: AI-assisted response drafts

Build:

- OpenAI integration
- Prompt construction
- Context retrieval
- Draft versioning
- Rationale and uncertainty fields
- Draft regeneration and rejection
- Human approval workflow

Exit criteria:

- A draft can be generated from a participant context and research goals
- The response cannot be sent or leave the review screen automatically

### Phase 4: Manual WhatsApp workflow

Build:

- Final French review
- Copy-to-clipboard confirmation
- Sent-response confirmation
- Sent timestamp entry
- Source-draft linkage
- Pending-send dashboard

Exit criteria:

- The complete manual workflow is represented and auditable
- No WhatsApp integration or automatic send exists

### Phase 5: Media

Build:

- Original media upload and storage
- Audio transcription
- Image descriptions
- Video metadata
- Representative frame extraction
- Scene/audio descriptions
- Human verification
- Explicit per-attachment analysis action; no automatic analysis on upload

Exit criteria:

- Original media remains intact
- AI-derived media outputs are marked as drafts
- Processing and failures are retryable
- Attachments can remain unanalyzed, and analysis can be requested later

### Phase 6: Search, export, backup, and hardening

Build:

- Cross-study search
- Word, PDF, and plain-text exports
- Encrypted application backups
- Configurable retention
- Participant withdrawal
- Full export and restore testing

Exit criteria:

- The application can recover from backup
- Exports preserve originals and approved versions
- Retention policies execute safely

### Phase 7: Pilot

Pilot with:

- Synthetic participants
- Synthetic French messages
- One real study context
- Real audio and media if approved
- Backups and restores
- Provider error cases
- Consent and override cases

Exit criteria:

- Acceptance criteria from the spec pass
- No confirmed material privacy, provenance, or data-loss defects
- The researcher can use the workflow independently

## Recommended Milestone Sequence

1. Architecture and database contract
2. Participant and text import vertical slice
3. Research context and DeepL vertical slice
4. OpenAI draft vertical slice
5. Copy and sent-response workflow
6. Local audio processing
7. Image and video processing
8. Search and exports
9. Backup, retention, and hardening
10. Pilot and release

## Cross-Agent Contracts

All agents must use:

- Stable IDs for participants and messages
- SHA-256 hashes for original media
- Immutable original text and original source files
- Separate version records for translations and drafts
- Research-context revision identifiers
- Provider request audit records
- No participant secrets in logs
- A common processing-status model
- A common review state model
- A common export manifest

## Minimum API Surface

- `/auth/*`
- `/studies/*`
- `/participants/*`
- `/messages/*`
- `/imports/*`
- `/translations/*`
- `/research-context/*`
- `/drafts/*`
- `/approvals/*`
- `/sent-responses/*`
- `/media/*`
- `/transcripts/*`
- `/search/*`
- `/exports/*`
- `/backups/*`
- `/retention/*`
- `/provider-settings/*`

## Acceptance Test Matrix

| Scenario | Required result |
|---|---|
| Create pseudonymous participant | Participant created without using phone number as ID |
| Paste French message | Original and timestamp preserved |
| Import WhatsApp text | Original file preserved and duplicates detected |
| Request DeepL translation | English version stored and provider visible |
| Edit translation | New version stored; original remains preserved |
| Generate draft | OpenAI draft includes rationale and source provenance |
| Consent override enabled | Warning shown before external processing |
| Consent override disabled | External provider action blocked |
| Approve draft | Approval and revision recorded |
| Copy French response | Copy action confirmed |
| Mark response sent | Sent record linked to approved draft |
| Attach media without requesting analysis | Original stored; no analysis or provider request starts |
| Request audio analysis | Local transcript and original stored |
| Request image analysis | Local draft description stored and editable |
| Request video analysis | Local metadata, frames, and analysis status stored |
| Search study | Original and derived records are searchable |
| Export Word/PDF/text | Originals and approved versions are included |
| Delete participant | Soft deletion and configured final retention applied |
| Restore backup | Participant, media, drafts, and provenance recover |
| Provider unavailable | Unsaved work remains in UI and retry is available |
| Unexpected import format | Original is retained and marked for review |

## Remaining Questions

### Provider security and approvals

1. Which OpenAI account and model are approved for the study?
2. Should OpenAI training retention be disabled contractually or by account settings?
3. Are DeepL API data-retention or data-processing terms approved?
4. Which region, if any, must provider processing use?
5. What institutional and participant approvals are required before real data is
   sent to either provider?

### Media

6. Which local transcription runtime is approved?
7. Which local image and video models may be installed?
8. What maximum upload size and video duration should be enforced?
9. Video analysis is intended to provide local transcription, metadata, frames,
   and scene/audio descriptions. Confirm whether any additional outputs are wanted;
   generated interpretation must remain clearly distinguished from verified facts.

### Study, exports, and deletion

10. What export structure is required for institutional submission?
