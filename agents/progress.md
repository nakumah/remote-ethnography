# Development Progress

Last updated: 2026-12-04

## Current status

**Documentation theme:** DOC-03 switches the Sphinx site to Furo. The full
strict HTML rebuild passed, and Furo CSS and 1,043 local links/styles were
verified across all 12 generated pages.

**Sphinx documentation:** DOC-02 adds researcher setup and workflow guides,
safety and recovery guidance, architecture and HTTP API documentation, a
curated frontend component map, and an autodoc backend reference. Key API
docstrings now describe contracts and failure cases. The strict Sphinx HTML
build passed; 12 generated pages and 758 local links/anchors were checked.
OpenAPI schema generation, Pylance syntax checks, and 54 focused backend tests
passed. The tests emitted a Starlette deprecation warning. The generated HTML
is ignored by version control and can be rebuilt using the instructions in
`docs/development.rst`.

**Code documentation:** DOC-01 is complete for named Python definitions and
frontend functions, classes, handlers and components, including tests and mock
views. Inline anonymous callbacks are not individually annotated; their
enclosing functions provide context. Python AST coverage and a frontend
declaration search found no missing documentation within those checks.
Pylance syntax checks and Python compilation passed, as did all 85 backend
tests and the frontend production build. FastAPI exposes route and model
docstrings in generated API documentation; application logic was not changed.
The backend tests emitted one existing Starlette deprecation warning.

**Search result detail review:** UI-20 is ready for researcher review. Search
cards select a responsive detail panel with full text and actions to copy or
open the relevant participant or original conversation message. Final-review
copying remains in the checked review workflow. Details are loaded on demand
and scoped to the participant; unconfirmed imports are excluded.
The frontend build and six focused search/workflow tests passed. Isolated
synthetic browser checks covered long text, copying and errors, detail retry,
selection races, clearing, conversation navigation and responsive panel
behavior at desktop, tablet and mobile sizes.

**Workspace search review:** UI-19 is ready for researcher review. Search
controls and pagination stay visible around a scrolling full-width card list;
clear resets the query, filters and results. Server-side pages reach beyond the
former 100-result limit, and existing search filters and links are retained.
The frontend build and five focused search/workflow tests passed. Isolated
synthetic browser checks covered 105 results, desktop/tablet/mobile layouts,
filters, clearing during a request, error/retry and opening a message. Paging
is not a snapshot if records change between requests.

**Media library review:** UI-18 is ready for researcher review. Filename and
file-type filters are fixed above a paginated media grid, with pagination
fixed below. Categories and exact formats filter on the server before counting
and pagination. The grid uses three columns on desktop and fewer on narrower
screens. Existing media actions and deletion safeguards remain available.

The frontend build and 15 focused media/deletion tests passed. An isolated
synthetic browser check verified the grid, scrolling and fixed controls at
1440×900, 900×768 and 320×568, plus pagination, combined filters, empty
results, image pop-out, download link, deletion confirmation, error and retry.
It did not verify actual audio/video playback or a Docker rebuild.

**Workflow refinement review:** UI-17 is ready for researcher review. Study
revision and new-work actions are now in the stage header, with fixed consent
and missing-study notices below it. Redundant workspace headings were removed;
message sources page newest first by recorded date. New response drafts use a
modal and retain excerpt selections. The independently scrolling right panel
shows the exact active current approved draft, or an empty state otherwise.
Final-review inputs have individual clear controls and confirmed clear-all.
Saved current reviews can be attached to the chat as linked immutable entries,
never originals or send records, and opened back in the workflow.

The frontend build and all 82 backend tests passed, including descending
cross-page/focus ordering, attachment ownership/confirmation/idempotence,
deletion freshness and cascading cleanup, backup round-trip preservation and
legacy schema-5 backup support. Isolated headless Edge checks exercised the new
header actions, fixed notices, nested draft modal and selection retention,
visible picker errors/retry, full immutable text and unapproved/superseded empty
states, clearing and cancellation, attachment and chat-to-review navigation.
All four stages passed fixed-header/footer/banner and overflow checks at
1440×900, 900×768 and 320×568, including mobile modal and side-panel fit.
The shared browser tools were unavailable, so a temporary local runner was used.
No live data or external providers were used; this was not a full accessibility
audit or Docker runtime check.

**Waves 2–3 complete; Wave 4 synthetic hardening completed.** Authentication, study context revisions,
participant records, notes, tags, consent updates, manual originals, and
WhatsApp `.txt` import are implemented. Long conversations use a scrollable
timeline with an accessible message composer. Do not use real participant data
or live provider credentials.

**UI review completed; Gate B passed.** The researcher approved the current UI
and requested the next phase. Media originals belong to a participant and may
optionally link to one of their messages; unlinked originals appear at upload time.

**New UI review:** the researcher approved the isolated conversation-first
design preview and requested a live frontend implementation. UI-11 applies
the new shell to the live workspace and is ready for researcher review.

**Latest conversation review:** the source-text notice is now an information
tooltip beside the message title, and the scrollable chat has a border. The
frontend build and synthetic desktop/mobile tooltip and border checks passed.

**Notes review:** the researcher approved the separate `/mock/notes` synthetic
preview and requested its implementation in the live notes and tags view.
UI-14 is ready for researcher review. The live view retains participant-scoped
notes, optional message links, tags and unsaved drafts when switching views.

**Translation and drafting review:** the researcher approved UI-15's separate
synthetic `/mock/workflow` preview. UI-16 applies the layout to the live view:
fixed stage navigation and footer, independently scrolling message/record lists,
source-specific translations, translation-request modals, searchable draft and
final-review lists, and retained unsaved artifact and manual-send inputs.
Provider confirmations, consent overrides, immutable version history,
multi-excerpt draft provenance and current-approval final-review checks remain.
Historical response translations stay accessible when their source draft is
superseded; these sources cannot be used for new requests or final reviews.

UI-16 is ready for researcher review. The frontend build and 23 backend workflow
tests passed. Isolated synthetic browser/API checks covered bounded message
paging and search, conversation-target page focus, source-specific translations,
retained edits across messages/drafts/stages, translation-modal Escape and
confirmation cancellation, save/approve/reject/retranslation, disabled providers,
explicit consent override and reset, multi-excerpt drafts, exact response-draft
versions, superseded-source access and stale-review blocking. Final review
provenance, copy recording with a clipboard stub, manual-send recording,
retained send inputs, participant isolation, message-load error/retry and
persistence after reload were checked.
All four stages passed fixed-navigation and overflow checks at 1440×900,
900×768 and 320×568; modal fit and mobile list focus return also passed.
The existing three mock routes loaded without API requests or page errors.
No live data or external providers were used. Clipboard was simulated; this
was not a comprehensive accessibility audit or Docker/Nginx runtime check.

Approved preview validation: the frontend build passed. Synthetic desktop, tablet and narrow-mobile browser
checks covered fixed navigation while lists scroll, message search and selection,
multiple translations and version history, the modal and Escape, local edits
across stages and messages, participant changes, empty states and route
isolation. No preview API calls or page errors occurred. Saving, approval and
provider actions are disabled. This was not a full accessibility audit or a
Docker/Nginx runtime check.

The frontend build and 9 research/search backend tests passed. An isolated
synthetic app and database were used for desktop, tablet and narrow-mobile
browser checks: note and tag search and scrolling, creation and persistence,
linked-message selection and viewing, duplicate-tag and invalid-note errors,
participant isolation, unsaved draft retention, mobile actions and focus
return. No live participant data or providers were used. This was not a full
accessibility audit or a Docker/Nginx runtime check.

The earlier notes mock build passed. Synthetic browser checks at 1440, 900 and 320 pixel
widths covered note and tag search, long-list scrolling, empty states, participant
switching, temporary drafts, disabled saving, keyboard focus and the tags toggle.
No preview API requests or page errors occurred. The existing mock and live
routes were checked; the live route's API was blocked during this routing check.
This was not a full accessibility audit or a Docker/Nginx runtime check.

The production frontend build and 80 backend tests passed. With a separate
synthetic database, browser checks covered account setup and sign-in/out,
participant creation and filtering, original messages, WhatsApp import,
participant-specific notes and tags, study settings, search, media upload and
pop-out, linked-media deletion, deletion confirmation and archive gating,
export and backup access, provider-settings navigation and retained workflow
edits. Desktop, tablet and narrow mobile layouts, mobile navigation, keyboard
focus, and persistence after reload were checked. No live providers were called;
native backup/restore and archive pickers were not exercised. This was not a
full accessibility audit or a Docker/Nginx runtime check.

The earlier isolated design preview was checked at
desktop, tablet, and mobile widths: participant selection, search and unread
filter, participant and workspace views, workflow stages, translation toggles,
context toggle, mobile back navigation, and keyboard focus. No API requests or
page errors occurred during those preview checks.

## Human-readable milestone tracker

| Milestone | Status | Notes |
|---|---|---|
| Record researcher decisions and identify remaining gates | Complete | Decisions are recorded in [development-plan.md](development-plan.md) and [multi-agent-execution-plan.md](multi-agent-execution-plan.md). |
| Security and operations feasibility review | Complete | Recommended server-side sessions, CSRF/host-origin checks, and key-handling safeguards are in [architecture-contract.md](architecture-contract.md). |
| Local media feasibility review | Complete | No local media engines/models were detected; the researcher has since explicitly skipped media analysis. |
| Publish initial architecture, API, data, and storage contracts | Complete | The first-wave baseline is in [architecture-contract.md](architecture-contract.md); decisions for later features remain open. |
| Wave 1: secure foundation and text workspace | Complete | Includes revisioned study settings, notes, tags, withdrawal status, and conversation layout. |
| Gate A: foundation checks | Complete | 21 backend tests, Python compile, frontend type/build, and synthetic browser checks passed. |
| Wave 2: translation and response drafts | Complete | Mock-provider workflow, explicit consent safeguards and concurrency checks passed. |
| Gate B: complete text workflow | Complete | 47 focused backend tests, frontend build and isolated synthetic browser/API workflow passed; no automatic WhatsApp sending. |
| Wave 3: media, search/export, and recovery | Complete (researcher-scoped) | Original media, exports, manual encrypted recovery and study deletion are available. Local analysis is skipped; scheduling is deferred. |
| Gate C: data integrity and recovery | Complete (re-scoped) | Integrity, export and restore checks passed; researcher accepted excluding skipped media analysis and its provenance checks. |
| Wave 4: hardening and pilot | Partial | Synthetic hardening complete; the selected local-only pilot still needs a native backup/restore operator check. |
| Gate D: release | Pending | Native picker and operator restore remain unverified; accessibility checks were focused, not a full screen-reader or WCAG audit. |

## Current blockers

- The researcher explicitly requested skipping audio, image and video analysis.
  No models are installed and no analysis is performed. The researcher supplied
  10-minute audio and 5-minute video limits, but these are not implemented or
  enforced while analysis is skipped. Original storage remains limited to
  250 MiB per file by default.
- The researcher chose a local-only pilot and accepted the stated deployment
  limitations. Keep providers disabled and do not supply live credentials.
  External provider terms, model, region and retention/training conditions were
  not supplied; no external processing of real data is approved.
- Any institution-specific export layout additions need approval. The researcher
  chose one document per participant with approved versions and final sent
  responses; embed images where possible and include original media as
  companion files.
- The researcher requested direct permanent participant deletion after saving a
  complete verified archive, replacing the earlier soft-delete-first decision.
  Existing backups and exports remain and must be managed separately.
- Docker network egress is not blocked, and other containers with access to the
  container network may reach the app. Windows directory ACLs are inherited.
  The researcher accepted these stated deployment limitations; local-only
  operation remains an operator requirement, not an enforced network block.
- The original media-analysis checks are excluded from re-scoped Gate C.
  The researcher described personal use and selected local-only processing;
  no real participant data was used during development or verification.
- Scheduled backups remain deferred pending a secure unattended credential
  strategy. Manual backups use a separate recovery key per backup.
- Native backup and restore dialogs have not been exercised. The researcher
  must verify saving and restoring a synthetic backup in a supported browser.
- No built-in account-password reset or change exists. Losing the researcher
  account password prevents login to both existing and restored workspaces.

## Verified implementation slice

- Backend: one-time researcher setup, local session/CSRF controls, participant
  and immutable manual-message APIs, plus content-free audit events.
- Frontend: account setup/login, participant creation, and manual original
  message entry. Long conversation history is independently scrollable.
- Research context saves as immutable revisions. Participant notes, tags, and
  consent changes are available; withdrawal retains existing records.
- Local search covers participants, originals, notes, tags, translation and
  draft versions, final reviews, and send notes, with participant, consent,
  tag, and UTC record-date filters.
- Wave 2 includes disabled-by-default provider settings, explicit consent
  overrides and audited requests, versioned translations and drafts, final
  review, browser copy and recording of manual sends. Provider calls have only
  been exercised with mock adapters.
- Export preview and unencrypted ZIP download support text, Word, and PDF with
  one document per participant, approved versions, recorded sends, and verified
  original WhatsApp and media files. Missing PDF glyphs fail explicitly.
  Eligible JPEG/PNG images are embedded in Word/PDF; others remain companions.
- SQLite schema upgrades are versioned and tested with existing synthetic records;
  newer unsupported schema versions fail explicitly.
- Import backend: source bytes and timestamps retained, sender mapping required,
  exact duplicates detected, and unrecognized formats blocked for review.
  The import UI supports preview, mapping, confirmation, and source download.
- Docker Compose packages the localhost app with a persistent volume; synthetic
  verification covered build, login, a greater-than-1-MiB import, original byte
  preservation, and session/data persistence across restart.
- Developer and Docker run instructions are in [README.md](../README.md).
- `backend\\.venv\\Scripts\\python.exe -m pytest -q`: 21 passed; one upstream
  Starlette/httpx deprecation warning.
- `backend\\.venv\\Scripts\\python.exe -m compileall -q app`: passed.
- `frontend\\npm ci` and `frontend\\npm run build`: passed.
- Synthetic browser smoke test on localhost: setup, participant creation, and
  message entry, import preview, mapping, confirmation, and duplicate handling
  succeeded. Original text and source timestamp matched exactly in an isolated
  database. Temporary data and test servers were removed.
- The supplied local sample's 156 timestamped headers were all recognized;
  its contents were not copied into test fixtures.
- A synthetic long-conversation browser check confirmed a bounded keyboard-
  focusable timeline, latest-entry scrolling, and an accessible composer.
- Current backend regression suite: `backend\\.venv\\Scripts\\python.exe -m pytest -q`
  passed 47 tests, including synthetic import through manual-send recording and
  approved-only exports in all three formats;
  Python compile and `frontend\\npm run build` passed. Docker
  Compose configuration validation passed. An isolated synthetic browser check
  exercised mock translation, draft approval, final French review, clipboard
  copy, and manual-send recording; no external HTTP or WhatsApp calls were made.
- Synthetic export checks covered preview and a Word download request in a browser,
  extracted PDF text including French accents, and Word/PDF rendering in an
  isolated Docker image with network disabled. The isolated data and image were
  removed. This earlier check did not verify media export or restore.
- UI review changes: separate editable participant details and notes/tags;
  responsive, hideable message-entry card; persistent import-review modal;
  separate translation/drafting view; and per-message original/current-approved
  translation controls. Only current approved message-sourced translations appear.
  The frontend was split into shared modules and feature components.
- Profile API tests passed (including CSRF, validation, audit, and original-message
  preservation); the complete backend suite passed 48 tests. Frontend type-check
  and production build passed. An isolated synthetic browser with a mock API
  checked participant editing, composer visibility and input preservation,
  approved translation choices, workflow preselection, modal Escape and retained
  mappings, navigation warning, import confirmation, and narrow-screen width.
  This mock UI check does not replace integrated backend/provider tests.
- Message-selection review: note links, translation sources, and draft excerpts
  use searchable modals with server-side pages; conversation history and import
  preview are also paginated. Full backend suite: 49 passed; frontend build
  passed. An isolated browser and real local API verified cross-page selections,
  participant isolation, note links, search-result focus, import preview, and
  5,080 synthetic messages with at most 30 conversation bubbles or 25 picker
  results rendered at once. No external provider requests were made.
- Latest UI review: transient success notices use dismissible toasts; actionable
  errors and safety/import warnings remain visible. Conversation bubbles show
  the participant pseudonym or ID. Workspace-wide provider settings have their
  own view, and translation/drafting uses four freely navigable stages that retain
  edits. Frontend build and 16 workflow backend tests passed. An isolated browser
  with mock providers exercised stage navigation, preserved inputs, provider
  settings, translation/draft approvals, final review, renamed bubbles, toasts,
  and narrow-screen width; no external provider calls were made.
- Notes and tags are already stored per participant; optional note links are
  validated against that participant's messages. The dedicated view and
  participant isolation were verified in an isolated two-participant browser
  check. Frontend build and eight research/search backend tests passed.
- Workflow errors and consent warnings now use dismissible toasts; essential
  provider safety guidance and the consent control remain visible. Linked notes
  show a 150-character message preview and open the full original with separate
  text and ID copy actions. Frontend build and 25 research/search/workflow tests
  passed. An isolated synthetic browser/API check verified previews, full text,
  clipboard actions using a stub, picker error/retry, consent and provider-error
  toasts; the disabled provider made no external call.
- Icon review: Lucide icons accompany action buttons, participant navigation,
  linked-message previews, and notification severities while retaining text
  labels. Frontend build passed; isolated synthetic browser checks covered
  navigation, note dialogs, success/error notifications, and a 375px viewport.
- Participant deletion: a complete ZIP must be saved and read back successfully
  before exact-name/ID confirmation; changed records require a fresh archive.
  Backend deletion is transactional and scoped to the participant. Frontend
  build and the complete 53-test backend suite passed. An isolated synthetic
  browser/API check exercised unsupported-browser,
  failed verification, stale archive, and successful deletion paths using a
  simulated file picker; a real native save dialog was not exercised.
- Gate B: provider calls no longer hold a database write lock during network
  processing. Conflicting participant or provider actions return a retryable
  error; concurrent regeneration edits are protected from overwrite. Thread and
  cross-process lock tests passed. A synthetic browser and real local API
  exercised import through mock translation, draft, approval, clipboard stub,
  and manual-send recording; no live provider or WhatsApp calls were made.
- Original media: bounded uploads, SQLite originals and SHA-256, participant
  isolation, optional message links, timeline playback, range requests,
  participant deletion archives and original-file exports are integrated.
  Browser archive readback and supported-browser export saving use bounded
  chunks. The combined backend suite passed 68 tests, the frontend build and
  Compose configuration passed. Synthetic browser checks covered linked images,
  WAV and MP4 playback, unlinked placement, message selection, export and
  deletion using simulated pickers. A separate Docker/nginx test accepted and
  verified an exact 250 MiB original, rejected 250 MiB + 1 byte, and verified
  250 MiB archive/deletion and companion export. Real native save dialogs were
  not exercised. Media analysis and encrypted restore remain outstanding;
  Gate C remains open.
- Current review is ready for researcher feedback: participant conversation
  search, image/video pop-outs, searchable media library, and typed-name/ID
  confirmation for message, chat, and media deletion. Selected-message removal
  also removes attached media and dependent data; affected WhatsApp source bytes
  are removed while other parsed messages remain. Clearing chat also removes
  unlinked media and unfinished imports. Existing external copies remain.
  `backend\\.venv\\Scripts\\python.exe -m pytest -q`: 74 passed (one upstream
  warning); `frontend\\npm run build`: passed. Synthetic real-API browser
  checks covered cross-page selection, search, PNG and MP4 pop-outs, invalid
  playback feedback, repository deletion, unsaved-note preservation for media
  deletion, and clear-chat confirmation. Schema 4-to-5 migration, stale
  previews, related-work cleanup, source removal, exports and participant
  isolation were covered by backend tests.
- Latest UI review completed: conversation deletion actions are grouped beside the
  search field, and non-system bubble actions are grouped in compact menus.
  Synthetic browser checks covered desktop/mobile positioning, outside-click
  and Escape dismissal, scroll dismissal, translation selection, media upload
  navigation, deletion confirmation and system entries. Translation choices
  were checked with synthetic mocked responses; no provider was called.
- Manual encrypted backup and isolated restore: snapshot includes originals and
  provenance but excludes sessions; per-backup recovery keys and passphrases
  independently unlock it. Backup integrity and original hashes are checked
  before a separate, unencrypted restore is offered. Full backend suite: 78
  passed; frontend build, Python compile, Compose configuration, isolated
  Docker/nginx backup-recovery check, and synthetic browser checks passed.
  Browser save and directory pickers were simulated; native dialogs have not
  been exercised. Scheduled backup remains deferred, and Gate C remains open.

## Latest Wave 3 verification

- The existing manual-retention policy was confirmed. Complete study deletion
  requires a fresh, saved and read-back encrypted backup, recovery-key
  acknowledgement, exact study title and unchanged snapshot; active provider
  requests block deletion. A synthetic backup restored original import bytes,
  linked media and notes, workflow versions and study/message provenance after
  deletion.
- `backend\\.venv\\Scripts\\python.exe -m pytest -q`: 80 passed, one upstream
  warning. Python compile, frontend build and Compose configuration passed.
  A synthetic real-API browser check exercised backup readback and deletion;
  its file picker was simulated, not a native dialog.
- Synthetic text, Word (rendered with LibreOffice), and PDF exports were
  inspected, including the embedded image and exact original companions.
  PDF and Word wrap long IDs and paths across lines. The researcher later
  accepted excluding local-analysis checks from Gate C.

## Latest Wave 4 verification

- The researcher chose a local-only pilot and accepted the stated deployment
  limitations. Keep both external providers disabled; this is not enforced by
  a network block. No live credentials or real participant data were used.
- Full backend suite: 80 passed, one upstream Starlette/httpx warning. Frontend
  type/build, Python compile, Compose configuration, and Docker image build
  passed. The network-disabled synthetic container passed authentication,
  original-message, encrypted-backup and recovery checks; nginx configuration
  passed and checked synthetic content and credentials did not appear in logs.
- A synthetic real-API browser exercised manual messages, WhatsApp import,
  mock-provider translation and draft approval, linked final review, simulated
  clipboard, and manual-send recording. Simulated provider and offline failures
  produced errors without losing unsaved edits. No external provider or WhatsApp
  request was made.
- Focused accessibility checks covered setup keyboard navigation, modal Escape
  and focus return, visible control labels across participant views, basic
  opaque-text contrast and a narrow viewport. Repeated errors previously pushed
  notifications outside the viewport; the stack is now bounded and scrollable,
  verified with 14 simultaneous errors at 375 by 812 pixels. This is not a
  comprehensive accessibility or screen-reader assessment.
- Synthetic backup and restore through the browser passed using simulated
  file/directory pickers, including rejection of an incorrect passphrase. Native
  picker and manual operator restore checks remain outstanding. Gate D and the
  real-data pilot are not declared complete.

## Update protocol

Update this file and [task-tracker.md](task-tracker.md) when a milestone changes
status, a blocker is resolved, or a gate is run. Record test commands and results
only after they have actually been run.
