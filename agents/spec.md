# Remote Ethnography Research Workspace - MVP Specification

**Current scope override:** The researcher requested skipping local audio, image,
and video analysis for this implementation. Analysis requirements below describe
the original MVP and are not implemented or accepted. The researcher supplied
10-minute audio and 5-minute video limits; they are not enforced while analysis
is skipped. Retention remains manual, and complete study deletion requires a
verified fresh backup and exact study-title confirmation. The researcher
accepted excluding media analysis from Gate C; details and conditions of
reported real-data approvals still need to be documented.

## 1. Purpose

Create a private, web-based workspace that helps one researcher conduct
WhatsApp-based ethnographic interviews while preserving the source conversation,
translations, research analysis, generated follow-up questions, and audit history.

The application assists the researcher. It does not send messages automatically
and does not make ethnographic conclusions without researcher review.

## 2. MVP User

- One named researcher
- One active study
- One or more participants
- French and English as the primary languages
- Manual WhatsApp sending and receiving

## 3. MVP Goals

The system must enable a researcher to:

1. Create and maintain one participant record per conversation.
2. Add original participant messages manually or through a supported chat export.
3. Store original text and timestamps without overwriting source data.
4. Translate French participant messages into English.
5. Translate reviewed English or French drafts into French.
6. Generate a research-aligned follow-up question or response draft.
7. Edit all translations and generated drafts.
8. Review and approve a draft before copying it for manual sending in WhatsApp.
9. Record the message sent, its translated source, and the approval time.
10. Search participant conversations and research notes.
11. Export selected or complete study records.
12. Protect participant records through authentication and access controls.

## 4. MVP Workflow

### 4.1 Participant setup

The researcher creates a participant record containing:

- Generated participant ID
- Optional display name or pseudonym
- Preferred language
- Consent status
- Optional participant notes
- Conversation status
- Creation and update timestamps

Raw phone numbers must not be used as a participant ID or displayed in the primary
participant list.

### 4.2 Import a participant message

The researcher can:

- Paste one or more WhatsApp messages, or
- Import a supported WhatsApp `.txt` chat export.

An import creates message records with:

- Import method
- Original text
- Participant or researcher sender
- Original timestamp, if available
- Processing status
- Source sequence

If the import format is uncertain, preserve the original text and mark it for
review instead of guessing.

### 4.3 Translation

The researcher selects a message and requests translation:

- French to English for participant messages
- English to French for drafted researcher responses

The application stores:

- Source text
- Source language
- Target language
- Translation text
- Translation provider and model
- Request time
- Version number
- Researcher approval status

Every translation is editable. Re-running translation creates a new version and
does not delete the previous version.

### 4.4 Research-aligned draft generation

The application sends the researcher-defined research context and relevant
conversation excerpts to an AI provider.

It produces:

- Suggested follow-up question or response
- Short rationale
- Relevant topic tags
- Confidence or uncertainty indicators
- Optional flags for missing context

AI output must be:

- Clearly labeled as a draft
- Not automatically translated or sent
- Editable before approval
- Traceable to the conversation excerpts used
- Protected from inventing participant facts

The researcher must be able to reject or regenerate a draft.

### 4.5 Review and send

The researcher reviews:

1. The original participant message
2. The English translation
3. The research-context match
4. The generated English or French draft
5. The final French translation

The researcher then:

- Edits the response
- Approves it
- Copies it to the clipboard
- Opens or switches to WhatsApp manually
- Sends it in WhatsApp
- Marks the send as completed

The system must not connect to WhatsApp or require a WhatsApp business account.

### 4.6 Sent-message recording

When the researcher marks a response as sent, the application stores:

- Final French text
- Source draft text
- English translation
- Approval time
- Sent timestamp entered by the researcher
- Optional link to the source participant message
- Optional send error or follow-up note

## 5. Research Context

The application stores study context separately from participant records.

Recommended fields:

- Study title
- Research question
- Study description
- Research goals
- Topics to explore
- Topics to avoid
- Desired tone
- Include/explanation questions
- Exclusion questions
- Participant boundaries
- French and English writing conventions
- Optional few-shot examples

Research context changes must create a revision or be recorded in the audit
history. A draft should indicate which research-context revision was used.

## 6. Media Support

### MVP

- Store media metadata for supported WhatsApp exports
- Allow manual attachment of image and audio files
- Support original, unmodified media retention
- Allow the researcher to request image descriptions and audio transcripts
  individually; importing or attaching media must not trigger analysis
- Allow the researcher to request local video analysis individually; upload or
  import must never trigger analysis
- Show image descriptions, transcripts, and video-analysis outputs as reviewable
  drafts
- Preserve original files and transcripts separately
- Allow participants and source timestamps to remain linked to media

### Post-MVP

- Direct import of WhatsApp media folders
- Speaker diarization
- Cross-media search

Media analysis is optional for each attachment; a researcher can retain the
original without analyzing it and request analysis later. For video, local
analysis means transcription, metadata, representative frames, and reviewable
scene/audio descriptions. Distinguish media not yet analyzed from processing
failures. No media analysis or external provider request is triggered
automatically by upload or import.

No AI-generated media interpretation is considered a participant fact unless the
researcher verifies it.

## 7. Core Screens

### 7.1 Dashboard

- Recent participant activity
- Pending translations
- Pending draft approvals
- Pending sent-message confirmations
- Consent or media warnings

### 7.2 Participant workspace

- Conversation timeline
- Original text and timestamps
- Translation panel
- Research notes
- Draft and approval panel
- Final French response
- Attached media

### 7.3 Study settings

- Research goals
- Topics and boundaries
- Tone and style
- Language settings
- AI provider configuration
- Retention settings

### 7.4 Review and export

- Participant record filter
- Search by text, date, tag, or status
- Selection of export scope
- Export preview
- Export format selection

## 8. Functional Requirements

### Must have

- Secure researcher authentication
- Participant pseudonym support
- Participant conversation timeline
- Manual message entry
- Supported WhatsApp text export import
- Source preservation
- French-English and English-French translation
- Research-context prompt configuration
- AI draft generation
- Translation and draft version history
- Human approval
- Manual copy/send workflow
- Media attachment metadata
- Audio transcription
- Search
- Export
- Audit log
- Soft deletion for study records

### Should have

- Draft comparison between AI versions
- Batch translation
- Topic tags
- Research-note templates
- Import duplicate detection
- Translation confidence warnings
- Provider fallback
- Study-wide search
- Scheduled local backup

### Will not be in MVP

- Automatic WhatsApp login or sending
- Automated follow-up scheduling
- Multi-researcher collaboration
- Public participant access
- Real-time WhatsApp synchronization
- Automated thematic coding as a finding
- Participant analytics or scoring
- Social-network graphing

## 9. Data Model

### Core entities

- `Study`
- `Participant`
- `ConversationMessage`
- `MediaAttachment`
- `Transcript`
- `Translation`
- `ResearchContextRevision`
- `ResponseDraft`
- `ResponseApproval`
- `SentResponse`
- `ResearchNote`
- `Tag`
- `AuditEvent`
- `ResearcherUser`

### Required relationships

- A study has many participants.
- A participant has many conversation messages.
- A message may have many translations.
- A message or draft may have many media attachments.
- A draft belongs to a research-context revision.
- A draft may generate an approval and one or more sent responses.
- A participant or message may have many research notes.

## 10. Versioning and Provenance

The system must preserve:

- Original text exactly as imported or entered
- Original media file hash
- Imported file name
- Import time
- Translation provider and model
- AI prompt or prompt revision
- Source message identifiers used for generation
- Research-context revision
- User edits
- Approval status and actor
- Send confirmation time

AI and translation artifacts must be non-destructive and revertible.

## 11. Privacy and Security

The MVP must support:

- HTTPS for any non-loopback deployment; the initial localhost-only deployment
  may use HTTP over loopback
- Secure password authentication
- Persistent browser session with configurable idle timeout (10 minutes by
  default) and maximum session age (30 days by default)
- Session invalidation and logout
- Strong secret handling
- Least-privilege database access
- No application-level encryption requirement for local database or media storage
- Application-managed encrypted backups
- Researcher-managed backup key stored in a password manager
- Server and provider audit logging
- Retain records by default until the researcher explicitly deletes them
- Participant deletion workflow
- Complete study export
- Complete study deletion

The MVP must minimize third-party data exposure:

- No participant data may be sent to an external provider unless provider approval
  is enabled for the specific action.
- External-provider use requires a visible warning and explicit researcher
  action. A researcher may override the warning when configured, including for a
  withdrawn participant; that override is auditable and is not consent or
  institutional approval.
- Provider selection must be visible to the researcher.
- Participant pseudonyms must replace names when feasible.
- Raw participant identifiers must not be included in prompts unless required.
- Provider use must be compatible with participant consent and institutional policy.
- Do not enable non-loopback binding without HTTPS and the applicable
  deployment/security approvals.

## 12. Consent and Retention

Before real-data deployment, the researcher must define:

- Whether transcript and media data may leave the local environment
- Whether AI providers are permitted to process participant data
- Whether provider requests may be retained or used for training
- Provider approval and institutional requirements
- Backup and export retention/deletion treatment
- The permanent-deletion process

The system must distinguish withdrawal from deletion. Marking a participant as
withdrawn retains existing records; external-provider processing then requires a
warning and an explicit, audited researcher override. The system must display
consent status and must not represent an override as participant consent.

## 13. Reliability

- Translation or AI-provider failure must not lose unsaved researcher edits.
- Provider timeouts must be visible and retryable.
- Draft generation must leave the conversation unchanged.
- Import should be resumable or repeatable without creating duplicates.
- Database writes should be atomic for message import and export.
- Deleted UI actions must use soft deletion unless explicitly confirmed as final.
- Service status must be visible for translation and transcription.

## 14. Accessibility and Usability

- Keyboard navigation
- Visible focus states
- Screen-reader labels
- Accessible color contrast
- Confirmation before approval or final deletion
- Clear loading and error states
- No AI output shown as a participant fact
- Bilingual labels where operationally useful
- Copy actions must provide confirmation

## 15. Acceptance Criteria

The MVP is complete when a researcher can:

1. Create a pseudonymous participant.
2. Import or paste a French WhatsApp message.
3. View the original text and a researcher-approved English translation side by side.
4. Add a research note and topic tag.
5. Generate a follow-up draft based on study context.
6. Edit and approve the draft.
7. Generate and edit a French version.
8. Copy the final French text to the clipboard.
9. Mark the response as sent.
10. Find both messages in participant search.
11. Export the participant record while preserving original text and approved versions.
12. Delete or withdraw the participant record according to the configured policy.
13. Attach media without triggering analysis, then optionally request a
    reviewable transcript or image/video analysis and retain the original.
14. Verify that no response is sent automatically.
15. Verify that external AI processing is not performed for a participant without
    the required consent or provider setting.

## 16. Open Decisions

The following decisions block the corresponding work or real-data use; they do
not block synthetic-data foundation development:

1. Approved local transcription, image, and video models and analysis-specific
   format and duration limits. The researcher chose to store image, audio, and
   video originals first, with a configurable 250 MiB per-file default; model
   selection and analysis are deferred.
2. Provider accounts/models, data-processing terms, training/retention settings,
   region, and institutional approval before real data is sent externally.
3. Any institution-specific additions to the export layout. The researcher chose
   one document per participant, packaged together, with approved versions and
   final sent responses, not unapproved or rejected versions. Embed images where
   possible and include original media as companion files with provenance and
   references in the documents.
4. Any institution-specific requirements for the agreed deletion policy:
   soft-delete first and require separate confirmation for permanent deletion.
   Existing backups and exports are retained; warn the researcher to manage or
   destroy those copies separately.
5. Backup implementation contract: passphrase rotation applies to future backups;
   preserve old passphrases for old backups and provide a separate
   researcher-managed recovery key.
