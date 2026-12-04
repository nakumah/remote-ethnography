# Wave 0 Architecture Contract

Status: coordinator baseline for the first implementation wave. This contract
does not authorize use of real participant data or live provider credentials.

## Confirmed runtime and scope

- Python/FastAPI API, React/TypeScript browser UI, and SQLite.
- Initial deployment is bound to localhost only; no LAN or public exposure.
- One researcher account; WhatsApp remains a manual workflow.
- Persistent browser login with a configurable idle timeout (10 minutes by
  default) and maximum session age (30 days, configurable).
- Original messages and media are preserved; generated work is stored separately.
- External providers are not called in the foundation. Provider requests must
  later require an explicit researcher action and policy check.
- A withdrawn participant is flagged and existing records are retained. External
  processing requires a warning and explicit, audited override; that override is
  not consent or institutional approval.
- Data is retained unless the researcher explicitly deletes it.
- Media analysis is skipped for this implementation at the researcher's request;
  no media processing is available or started.

## Application boundaries

- The browser calls same-origin `/api/*` endpoints. Development tooling may proxy
  those paths to FastAPI; the application must not enable general cross-origin
  access. The default Vite development origins (`localhost:5173` and
  `127.0.0.1:5173`) are explicitly trusted; any alternate dev origin must be
  added to `RESEARCH_ETHNOGRAPHY_ALLOWED_ORIGINS`.
- The API binds to loopback. It validates expected host/origin values and does
  not accept arbitrary network clients.
- Persistent application state lives under a configurable local data directory.
  SQLite and media files need not be encrypted at rest; access permissions should
  be limited to the researcher account where the operating system supports it.
- Keep original imports, source messages, derived translations/drafts, audit
  events, and media as distinct records/artifacts.
- No participant content in logs. No automatic WhatsApp actions, provider calls,
  or media analysis.

## Initial API contract

- `GET /api/health`: liveness only; no sensitive data.
- `GET /api/auth/status`: whether the one-time researcher setup is required.
- `POST /api/auth/setup`: create the sole researcher account only if none exists.
- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/session`.
- Setup/login accept a username and password. Authenticated session responses
  include the username and a session-bound CSRF token.
- `GET /api/participants`, `POST /api/participants`, and
  `GET /api/participants/{participant_id}`.
- `PATCH /api/participants/{participant_id}` atomically updates pseudonym,
  preferred language, and consent with content-free audit events, without
  changing source messages.
- `GET /api/participants/{participant_id}/messages` and
  `POST /api/participants/{participant_id}/messages` for manually entered
  original messages.
- `GET /api/participants/{participant_id}/messages/page` returns `{items, total,
  offset, limit}` in source-list order. It supports bounded pages (maximum 100),
  Unicode-casefolded substring search `q`, `selectable=true` to exclude system
  entries, `order=oldest|newest` (default oldest), `latest=true`, and `focus_id`
  to locate a message's page in the requested order. Newest ordering reverses
  recorded date, import sequence and ID across the complete result, not just
  each page. Ambiguous source timestamps are not parsed. Confirmed
  imports and manual originals share the same participant-scoped results.
- `GET /api/search` accepts `offset` (default 0) and `limit` (default and
  maximum 100), returning `{results, has_more, offset, limit, truncated}`.
  Results are grouped by source table and ordered by record ID within
  each group. `truncated` remains an alias for `has_more`; pages are not a
  snapshot across requests, so changes between pages may shift results.
- `GET /api/search/detail` accepts `participant_id`, `record_id`, and search
  `kind`, returning the complete matched `content` only for that participant.
  Unconfirmed imported messages and missing or mismatched records return 404.
- `POST /api/imports/whatsapp-text` accepts JSON `{participant_id, filename,
  content_base64}` and returns a stored preview:
  `{id, participant_id, filename, sha256, status, duplicate, sender_labels,
  sender_mapping, warnings, entries}`. Each entry contains `{sequence, kind, sender_label,
  source_timestamp, original_text}`. Kinds are `message` and `system`.
- `GET /api/imports/{import_id}` retrieves a saved preview.
- `GET /api/imports/{import_id}/source` downloads the exact original bytes.
- `POST /api/imports/{import_id}/confirm` accepts `{sender_mapping}` mapping
  every sender label to `participant` or `researcher`, and returns the confirmed
  preview. A repeated confirmation must not duplicate entries.
- Support the supplied bracketed WhatsApp `.txt` export: preserve multiline
  messages, sender labels, system/call entries, omitted-media placeholders,
  and original timestamp strings. Do not interpret ambiguous dates or timezones.
  Show the complete preview and require explicit sender mapping before import.
- Originals are stored as exact bytes in SQLite alongside SHA-256; a repeated
  source hash for the same participant returns its existing import. Unsupported
  or uncertain input is saved and visibly marked for review, never silently
  discarded or confirmed as a complete conversation.
- Participant records use generated IDs and optional pseudonyms, preferred
  language, consent status, and creation time. Message records store sender,
  immutable original text, optional source timestamp, and entry method.
- Import preserves the uploaded source file and raw text. Exact duplicate hashes
  must not create duplicate messages. Unrecognized formats, ambiguous timestamps,
  or unmapped senders remain review-required; never guess sender identity or
  silently normalize/overwrite the source.
- All data routes require an authenticated session. State-changing routes require
  CSRF protection. Authentication, setup, and health endpoints are narrowly
  exempted as appropriate.
- Translation/drafting, media, export, backup, and deletion routes are not part
  of this first coding slice; they require later published contracts. Manual
  messages may also be entered from copied WhatsApp text.

## Session and local-security baseline

- Use a cryptographically random opaque session token in an `HttpOnly`,
  `SameSite=Strict` cookie, with server-side session state, idle expiry, and a
  30-day maximum age by default.
- Rotate session tokens on login; invalidate on logout and password change.
- Use a strong password hash, constant-time verification, and bounded login
  attempts. Never log passwords, tokens, or participant content.
- Protect state-changing API calls with a session-bound CSRF token; validate
  `Host` and `Origin` against the local application origin.
- Set `Secure` cookies when served over HTTPS. Localhost development may use
  HTTP; this exception must not make non-loopback HTTP deployment appear safe.
- Do not store backup key material in the database, logs, or backup payload.
  The researcher manages it in a password manager. Backup format, KDF, rotation,
  and lost-key recovery require a separate implementation contract and restore
  tests.

## Initial data invariants

- Use stable generated IDs; do not use phone numbers as participant identifiers.
- Withdrawal and deletion are separate operations.
- Preserve original message text exactly; edits/translations/drafts are separate
  versioned artifacts.
- Persist sender, timestamp when available, entry/import method, source sequence,
  and review status. Uncertain imports require researcher review rather than
  guessed parsing.
- Audit security-sensitive actions and provider override acknowledgments without
  copying participant content into audit details.

## Decisions still required

- Local media analysis was skipped by the researcher. Approved models, runtime
  and formats would require a new decision if revisited. The suggested 10-minute
  audio and 5-minute video analysis limits are not enforced. Original media
  storage has a configurable per-file limit defaulting to 250 MiB.
- Provider accounts/models, contractual terms, data region, and institutional
  approval before real participant data can be sent externally.
- Any institution-specific export layout additions. Package one document per
  selected participant; include approved versions and final sent responses,
  excluding unapproved and rejected versions. Embed images where possible,
  include all original media as companion files, and include provenance and
  references in every document format.
- Any institution-specific requirements for deletion. The researcher now
  requests direct permanent participant deletion after saving and verifying a
  complete archive and typing the exact pseudonym or, if absent, participant
  ID. This supersedes the earlier soft-delete-first decision for participants.
  Existing backups and exports remain; warn the researcher to manage or
  destroy copies separately.
- Implement future-backup-only passphrase rotation and a separately managed
  researcher recovery key; the authenticated backup format, key wrapping,
  recovery-key lifecycle and restore verification still require a detailed
  implementation contract.

Until these are resolved, leave the corresponding features disabled or blocked;
do not infer approvals or invent destructive defaults.

## Wave 1 study and participant notes contract

- `GET /api/study` returns the single study's latest revision or `null` when
  not configured. `PUT /api/study` accepts `{title, research_question,
  description, goals, topics_to_explore, topics_to_avoid, desired_tone}` and
  returns the latest study record including stable `id`, `revision_id`,
  `revision`, `created_at`, and `updated_at`. Saving creates a new revision;
  prior revisions are not overwritten.
- `GET /api/participants/{participant_id}/notes` and `POST` with
  `{text, message_id}` list and add participant notes. `message_id` is optional;
  when supplied, it must belong to that participant, including confirmed
  imported messages. Notes return `{id, participant_id, message_id, text,
  created_at}` and are not written to logs or audit details.
- `GET /api/participants/{participant_id}/tags` and `POST` with `{name}` list
  and add participant tags. Tags return `{id, participant_id, name, created_at}`;
  duplicate names for a participant are rejected case-insensitively.
- `PATCH /api/participants/{participant_id}/consent` with `{consent_status}`
  updates and audits the status. Withdrawal retains all existing data and is
  distinct from deletion.
- These endpoints require authentication; writes require CSRF protection. No
  external-provider action is introduced.

## Wave 2 text workflow contract

- Provider settings are workspace-wide and disabled by default. `GET/PUT
  /api/provider-settings/{deepl|openai}` exposes the enabled flag, consent
  policy, credential/model availability and warning, but never credentials.
  Settings and all generation actions require authentication; writes require
  CSRF. OpenAI requires an explicitly configured `OPENAI_MODEL`; no model choice
  constitutes institutional or provider approval.
- Translation and draft endpoints require explicit confirmation, a study
  revision, participant-owned sources, an enabled provider, server-side
  credentials, and consent-policy validation. Non-obtained consent is blocked
  unless the configured warning policy and per-request override both allow it.
  Provider intent and any override are committed to the audit before the
  external call, without participant content or keys. Errors are surfaced.
- Generated text is stored separately from source originals with immutable
  source snapshots, provider/model, study revision, and editable append-only
  review versions. Translation regeneration appends a version. Drafts are
  suggestions and are never automatically translated or sent.
- Final reviews require explicit confirmation and a current approved draft.
  Optional linked French and English translations must be current, approved and
  match the draft or one of its original message sources. Copy eligibility and
  action recording reject stale approvals. Copy happens in the browser; sending
  occurs only in WhatsApp. Sent actions record the researcher's timezone-aware
  timestamp and optional note.
- CSRF-protected `POST /api/participants/{id}/final-reviews/{review_id}/conversation-link`
  accepts `{confirmed: true}`, validates participant ownership and current
  approvals, and idempotently returns `{review_id, created_at}`. Final-review
  listings expose the optional `conversation_link`. No original message or send
  action is created. Schema 6 adds `workflow_conversation_links`; its foreign
  key cascades with review deletion. Links are included in deletion freshness
  checks, complete participant archives and encrypted backups. Schema-5 backups
  remain validated against the prior schema and upgrade when opened.
- Provider calls commit intent before calling the external service and do not
  hold a SQLite transaction during the call. Cross-process OS file locks
  serialize each participant and each provider: conflicting participant
  profile, consent, deletion, or provider-setting changes return 409 and must
  be retried after processing. Concurrent requests for the same provider also
  return 409. Regeneration checks the base version again after the call; a
  concurrent edit causes a stale-version error rather than overwriting work.
  The shared data directory must support OS advisory locks.

## Initial export contract

- Authenticated CSRF-protected `POST /api/exports/preview` takes selected
  participant IDs and `txt`, `docx`, or `pdf`; it returns complete document text,
  companion source-file paths and hashes, and a snapshot checksum. `POST
  /api/exports` requires that checksum and explicit confirmation; changed
  content is rejected until re-previewed. The response is an unencrypted ZIP
  with one document per participant and exact imported source bytes.
- Exports include study context revisions, originals, notes, tags, approved
  translation/draft versions and recorded sent responses; unapproved or
  rejected versions and unsent reviews are excluded. Original import hashes are
  verified before export, including sources awaiting review.
- Select at most 50 participants and 100 MiB of uncompressed document text and
  WhatsApp originals; media companions are not subject to that aggregate limit. Word and
  PDF reject unsupported control characters, and PDF rejects missing glyphs
  explicitly rather than silently substituting text. Export creation is audited
  without participant content.
- Original media are verified and included as companions. Valid JPEG/PNG images
  up to 10 MiB and 20 million pixels are also embedded in Word/PDF; other media
  remain companions. Synthetic restore and actual export inspection passed.

## Original media contract

- `GET /api/participants/{id}/timeline` pages original messages, unlinked
  media and linked final reviews in record order. A final-review entry has
  `{kind: "final_review", review: {id, french_text, attached_at}}`; it is not an
  original or a sent message. Linked media are returned with the corresponding
  message. The optional `q` searches original and linked-review text case-insensitively and
  excludes unlinked media. A message-picker API remains text-only.
- Authenticated `GET /api/participants/{id}/media-limit` reports the per-file
  byte limit. CSRF-protected `POST /api/participants/{id}/media` accepts raw
  bytes and `X-Media-Filename` (percent-encoded UTF-8), `X-Media-Type` and
  optional `X-Media-Message-Id` headers; the optional message must belong to
  that participant. `GET /api/participants/{id}/media/{media_id}` streams the
  original with authenticated participant scoping and byte-range support.
- `GET /api/participants/{id}/media` provides paginated, case-insensitive
  filename search over the participant's originals. Optional `media_type`
  filters by image/audio/video category or an exact supported MIME type before
  counting and pagination; unsupported filters return 422.
- Original bytes, MIME, size, hash, filename, optional link and upload time are
  retained transactionally in SQLite schema 6. A temporary file within the data
  directory bounds upload memory; the transaction rolls back incomplete writes.
  The default limit is 250 MiB, configurable up to 900 MiB. Media type and
  browser codec support differ; no analysis or provider call is started.
- Complete deletion archives contain original media and metadata; participant
  deletion verifies integrity and snapshot freshness before removing records.
  Browser archive saving and readback use bounded chunks. Temporary files,
  database journals, backups and exports can retain copies; forensic erasure
  is not guaranteed.

## Conversation deletion contract

- CSRF-protected `POST /api/participants/{id}/deletions/preview` and `/commit`
  accept selected message IDs, one media ID, or the full chat. Commit requires
  the exact participant pseudonym or full ID and the preview checksum; a changed
  impact is rejected. No archive is required for these operations.
- Selected messages remove attached media, linked notes, directly and downstream
  dependent workflow artifacts, reviews and actions. Affected WhatsApp source
  bytes are removed while other parsed entries remain. The import metadata and
  hash persist, downloads return 410 and unchanged reimports return 409.
  Clearing chat removes all imports and all media, including unlinked files.
- The commit is participant-guarded and transactional. Other participants,
  unrelated participant records, existing backups and exports are not removed.
  SQLite secure deletion is enabled, but forensic erasure is not guaranteed.

## Manual backup and isolated restore contract

- Each manually created backup is an authenticated encrypted snapshot of the
  SQLite workspace, including originals and provenance. Browser sessions and
  login-attempt state are excluded; the researcher account is retained.
- Each backup has a newly generated recovery key, independently capable of
  unlocking that backup. The researcher saves it separately in a password
  manager. Passphrase changes affect only subsequent backups; neither plaintext
  passphrases nor recovery keys are stored in the workspace or backup.
- Restore authenticates and validates the snapshot before offering an
  unencrypted SQLite file in a new directory selected by the researcher. It
  never replaces the running workspace. Restoring older data may reintroduce
  deleted records. Temporary files and the restored directory are unencrypted.
- Scheduled backups remain deferred pending a secure unattended credential
  strategy. Local media analysis is skipped.

## Complete study deletion contract

- Study settings offers permanent deletion of the study and all participants,
  originals and associated records. A backup requested for deletion includes a
  fingerprint of study data; the browser saves and reads back the encrypted
  file, requires recovery-key acknowledgement, and requests exact current
  study-title confirmation.
- The authenticated, CSRF-protected deletion transaction blocks active provider
  work, verifies media integrity and rejects changes since the backup. Account,
  sessions and provider settings remain. Existing backups, exports, provider
  copies and storage snapshots are not removed; forensic erasure is not
  guaranteed. As with participant archive saving, file readback is verified by
  the browser and the server relies on the client's saved-file acknowledgement.
