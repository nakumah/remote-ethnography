# Multi-Agent Execution Plan

## 1. Purpose and scope

This plan turns the [development plan](development-plan.md) into coordinated,
parallel implementation work. The product requirements remain in
[spec.md](spec.md). This document is a plan only; it does not authorize an
implementation run.

The user's later decisions take precedence where the earlier documents differ:

- The original MVP includes local video analysis, not just video metadata.
  The researcher subsequently requested that all media analysis be skipped
  for the current Wave 3 scope.
- Media analysis is optional and explicitly triggered by the researcher per
  attachment; importing or uploading media never starts analysis automatically.
- External-provider consent behavior is configurable: it may warn and allow an
  explicit researcher override. The override does not itself establish consent
  or institutional approval.
- Preserve original messages, imports, and media where available.
- Use Word, PDF, and plain-text exports.
- Use Python/FastAPI, React, SQLite, and Docker Compose with persistent storage.
- Do not require encryption of local database or media storage; retain encrypted
  application-managed backups.

The coordinator must reconcile these differences in the specification before
implementation. The withdrawn-participant behavior is now specified below;
provider and institutional approvals are still required before real data is
processed.

Researcher decisions recorded for this run:

- Run the initial app on localhost only.
- Use a persistent browser session with a configurable idle timeout (10 minutes
  by default).
- Keep encrypted-backup key material in the researcher's password manager.
- Mark withdrawn participants as withdrawn and retain existing records. External
  provider actions may proceed only after a warning and explicit, audited
  researcher override; this is not consent or institutional approval.
- Retain data by default until the researcher explicitly deletes it.
- Embed images where possible and include all original media as companion files;
  documents must include provenance and references.
- Include approved versions and final sent responses in exports, not unapproved
  or rejected versions.
- Package one document per selected participant.
- For participants, require a verified complete archive and typed confirmation
  before permanent deletion, superseding the earlier soft-delete-first decision.
  Keep existing backups and exports; warn the researcher to manage or destroy
  those copies separately.
- Passphrase rotation applies to future backups; old backups retain their old
  passphrase. A separate researcher-managed recovery key is required.
- Store image, audio, and video originals with a configurable 250 MiB per-file
  default, attached to a participant with an optional link to a message belonging
  to that participant. Local analysis models are deferred and must not run automatically.
- All local audio, image and video analysis is skipped for this implementation.
  The researcher supplied 10-minute audio and 5-minute video limits, but these
  are not enforced while analysis is skipped. Do not install models or
  substitute cloud processing.
- Retain records until explicitly deleted. Complete study deletion requires a
  verified fresh encrypted backup and exact current study-title confirmation.

## 2. Execution rules

1. The coordinator owns the plan, architecture decisions, integration, and
   final acceptance. The researcher resolves product and ethics decisions.
2. Delegate bounded tasks to the smallest useful set of agents. Agent roles can
   be combined; all eleven roles in the development plan need not run at once.
3. Use synthetic data until privacy, provider, and deployment approvals are
   complete. Never put participant data or credentials in agent prompts,
   fixtures, logs, screenshots, or commits.
4. No WhatsApp integration or automatic sending. AI output is a suggestion
   requiring researcher review; do not claim hallucinations can be eliminated.
5. Agents write focused tests alongside behavior, but run tests at the critical
   gates below rather than after every feature. Fix gate failures before proceeding.
6. Do not trade away privacy, original preservation, or restore verification to
   save tokens. Run a focused check earlier if a failure blocks integration or
   a high-risk change cannot safely wait for its scheduled gate.
7. Prefer summarised agent handoffs: changed files, contracts, decisions, known
   risks, and checks performed. Do not repeatedly transmit entire source files.
8. Use the existing shared workspace without concurrent writes to the same files.
   The coordinator integrates changes; agents must not commit, merge, or overwrite
   other agents' work unless explicitly assigned.

## 3. Ownership and integration

File paths will be established during architecture setup. The boundaries below
are ownership areas, not a prescribed directory structure.

| Owner | Exclusive area while assigned | Handoff |
|---|---|---|
| Coordinator | App wiring, dependency manifests, shared contracts, migrations, final integration | Integrated build and decisions |
| Data and import | Domain persistence, text import and provenance | API/service contract, schema requests, fixtures |
| Security and operations | Authentication, consent policy, retention, encrypted backup | Policy interface, configuration, threat-model findings |
| Provider workflow | DeepL, OpenAI, context and versioned draft services | Provider interfaces, error behavior, provenance |
| Media | Original media storage and local processing adapters | Storage/processing contract, supported formats and limitations |
| Frontend | React screens and user workflows | API needs, UI behavior and accessibility notes |
| Search and export | Search and Word/PDF/text export modules | Export manifest, inclusion and omission behavior |
| Verification | Shared integration and end-to-end test suites at gates | Results, failures and evidence |

- Only the coordinator edits shared API definitions, app entry points,
  configuration, manifests, and migration ordering. Other agents submit precise
  requested changes in their handoffs.
- Agents may propose schema or API changes, but must not unilaterally change a
  published contract while another agent uses it. The coordinator versions and
  communicates accepted changes.
- Agent-specific tests belong with the assigned feature. Shared integration tests
  are coordinated by the verification owner.
- If an agent needs another owner's file, it requests a change or hands off a
  patch; the coordinator resolves ownership before editing.

## 4. Dependencies and waves

### Wave 0: Architecture and decision gates

**Owner:** coordinator; security and media specialists may work in parallel on
bounded feasibility reviews.

- Establish repository layout, API and data contracts, storage boundaries,
  migration strategy, and a synthetic-data test strategy.
- Apply the recorded localhost, session, backup-key, and withdrawal decisions;
  finalize backup/restore design and recovery behavior.
- Apply the recorded warning/override policy and define provider approval gates
  before real data can be sent externally.
- Assess local transcription and image/video feasibility. The current host
  inventory found no media engines/models; approved models, formats, and limits
  remain blocked. Do not equate video processing with verified interpretation.
- Define export completeness: how Word/PDF/text represent original media,
  versions, and provenance; specify any companion files required.
- Identify institutional approvals and provider terms required before real data.

**Handoff:** agreed contracts and decisions; unanswered decisions identified
with their blocking work. Implementation of independent areas may proceed using
synthetic data, but blocked decisions must not be silently assumed.

### Wave 1: Secure foundation and text workspace

After Wave 0 contracts, run these workstreams in parallel:

1. **Data and import:** study and participant records, immutable original text,
   manual entry, supported WhatsApp text import, ambiguous-import review, notes,
   tags, and provenance.
2. **Security and operations:** local password authentication, optional secure
   persistent sessions, consent policy interface, audit events, and local access
   controls.
3. **Frontend:** application shell, login, study and participant screens, and
   conversation/import interface against the agreed contract.

The coordinator integrates contracts and shared wiring. Provider calls remain
disabled until their policy enforcement is implemented.

**Gate A — foundation:** run the smallest combined backend and frontend
build/type checks and focused integration tests covering authentication,
participant creation, import ambiguity, original preservation, audit events,
and absence of external provider calls. Resolve failures before Wave 2 integrates.

### Wave 2: Translation, drafts, and manual response

After Gate A, work in parallel:

1. **Provider workflow:** DeepL and OpenAI adapters, research-context revisions,
   translation/draft versions, source references, and explicit error states.
2. **Security and operations:** configurable policy enforcement for both
   providers, warning/override auditing, and provider settings.
3. **Frontend:** review, edit, approval, final French copy, and manual sent
   confirmation. Integrate against agreed provider and policy contracts.

The coordinator verifies that the final French text, approved revision, source
draft, and actual sent confirmation remain linked. Provider requests use mock
services in automated tests; no participant data or live credentials are needed.

**Gate B — complete text workflow:** run combined integration and end-to-end
tests from import through translation, draft, approval, copy, and recorded send.
Cover provider failures, saved edits, version history, provenance, both configured
policy modes, explicit override, and absence of automatic WhatsApp sending.
Resolve failures before real-data consideration.

### Wave 3: Media, search/export, and recovery

After core contracts are stable, run these workstreams in parallel:

1. **Media:** original upload and hash, local audio transcription, local image
   description, and local video extraction and analysis. Keep all generated
   artifacts reviewable and distinct from source media. Start analysis only on
   explicit request, allow it later, and distinguish not requested from failure.
2. **Search and export:** participant/study search and Word, PDF, and plain-text
   exports, including source and revision information according to the agreed
   export manifest.
3. **Security and operations:** configurable retention, withdrawal/deletion,
   encrypted backup and restore, and documented handling of originals in backups.
4. **Frontend:** media review, search, export, backup, and retention interfaces,
   sequenced against the other workstreams' published contracts.

If local video tooling or hardware is unavailable, mark video analysis blocked;
do not silently substitute cloud processing or claim the MVP is complete.

**Gate C — data integrity and recovery:** run combined tests for media source
hashes, no automatic media analysis or provider call on upload, explicit
local-only processing, transcript and analysis provenance, export
contents, retention/withdrawal behavior, and encrypted backup/restore. Verify a
restored dataset including source files, versions, and links. Review actual
sample Word, PDF, and text exports. Resolve failures before the pilot.

The researcher-scoped Wave 3 implementation excludes media analysis. Applicable
synthetic integrity, export and recovery checks passed. The researcher explicitly
accepted the exclusion, so re-scoped Gate C is complete; the original
media-analysis and provenance checks were not run.

### Wave 4: Hardening and pilot

After Gates A–C pass:

- Integrate remaining work and run the project's full applicable build,
  type-check/lint, and acceptance suite once.
- Review authentication/session behavior, local access controls and backup key
  recovery, provider network boundaries, logs, and access controls.
- Exercise the end-to-end workflow and accessibility with synthetic data,
  including offline/provider failure cases.
- Obtain researcher and institutional approval for the deployment, consent,
  provider terms, data residency, retention, and deletion policies.
- Only then consider a controlled real-data pilot; do not send real data to
  external services without the applicable approvals and policy settings.

**Gate D — release:** all agreed MVP acceptance criteria pass, unresolved
security/data-loss risks are addressed or explicitly accepted by the researcher,
and the backup restore and operator instructions have been demonstrated.

The researcher selected a local-only pilot and accepted the stated loopback,
Windows ACL and Docker network limitations. External providers must remain
disabled; this is an operational restriction, not a network block. Synthetic
checks passed, but native backup/restore dialogs and operator demonstration
remain unverified, so Gate D remains open.

## 5. Handoff format

Each agent returns:

- Assigned objective and status: complete, partial, or blocked
- Files changed and ownership boundary
- Implemented behavior and contract changes requested
- Dependencies or decisions needed from another owner
- Tests added and checks actually run, including failures
- Privacy, compatibility, and integration risks

The coordinator checks handoffs against the contracts, integrates in dependency
order, records blockers, and runs the next gate. A missing handoff or failing
gate is not treated as completion.

## 6. Testing cadence and escalation

- **During feature work:** add focused tests with implementation; batch their
  execution at the next applicable gate. Do not run a full suite per feature.
- **At gates:** the verification owner runs one combined relevant test selection
  plus the build/type checks needed for the integrated changes.
- **On failure:** isolate and fix the failing area, rerun the smallest affected
  selection, then rerun the gate selection before declaring it passed.
- **Early exception:** run a focused check before a gate when required to unblock
  work or validate a security, data-integrity, or shared-contract risk.
- **Final release:** run the full applicable suite once, in addition to the
  restore, export inspection, and policy checks listed above.

## 7. Remaining decisions blocking specific work

| Decision | Blocks |
|---|---|
| Local analysis was skipped by the researcher; models, runtime and formats would require approval if revisited | Original Gate C media-analysis acceptance |
| Provider account/model, terms, region, and institutional approval | Real-data use and final policy enforcement |
| Any institution-specific export layout additions | Release and institutional approval |

These are decision gates, not permission to invent answers. The coordinator
should ask the researcher when a decision becomes necessary.
