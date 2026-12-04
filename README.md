# Remote Ethnography Research Workspace

The project has completed the researcher-scoped Wave 3 work. It supports local researcher setup and login,
participant records, manual entry and WhatsApp `.txt` import, revisioned study
settings, notes, tags, consent-status changes, and participant exports.
Translation and response drafting are available behind disabled-by-default
provider settings. Use synthetic data only until all required consent,
provider, and institutional approvals are in place. Media analysis is
skipped by researcher request and is not implemented. Manual encrypted backups and isolated restore are available.
Original media upload and viewing are
available; uploading never starts analysis. WhatsApp sending is always manual.

The researcher selected a **local-only pilot**: keep both external providers
disabled and do not supply live provider credentials. This is an operator
requirement, not an enforced network block. Translation and draft generation
are unavailable without enabling an external provider.

For the researcher and developer guides and generated backend reference, see
the [Sphinx documentation](docs/index.rst). To build and open the HTML site,
follow the [documentation build instructions](docs/development.rst).

The live workspace uses a navigation rail, searchable participant list and
conversation-first layout. On narrow screens, select a participant to open the
workspace and use **Back to conversations** to return to the list. Workspace
search, study settings, exports, provider settings, backup and sign-out are on
the navigation rail. The optional context panel shows the selected participant's
latest note, tags and current study; it is hidden on smaller screens.
The notes and workflow views use their own panels instead of this context panel.

Each participant has separate **Conversation**, **Media library**, **Details**,
**Notes & tags**, and **Translate & draft** views. Edit the
pseudonym, preferred language, and consent in **Details**. Notes and
tags belong to the selected participant. In **Notes & tags**, search the
loaded notes or write a new note at the bottom. Open **Participant tags**
to search or add tags; tags are not attached to individual notes.
Notes can optionally link to one of that participant's messages. Select a linked-message preview to see the full
original and copy either its text or ID. Conversation history
loads 30 messages per page and scrolls independently; use **Previous messages**,
**Next messages**, or **Jump to latest** to navigate.
The information icon beside **Original messages** explains how source text is handled.
**Search original messages** filters the participant's source text; unlinked
media are hidden while a search is active.
Use **Hide message panel** or **Show message panel** to control the message-entry area.
Each message can open the translation view with that original preselected.
When available, a bubble can display a current approved translation instead of
the original, with a choice among approved translations. Only the latest approved
version of each message-sourced translation is offered; original text remains
unchanged. Participant bubbles show the participant's pseudonym or ID when no
pseudonym is set.
Search covers participant pseudonyms, original messages, notes, tags, generated
text versions, final reviews, and send notes. Filters
include participant, consent status, tag, and UTC record date; an imported
message's record date is its import date, not its ambiguous source timestamp.
Use **Search filters** to configure them, and **Clear search** to reset the
query, filters and results. The fixed footer pages through all matches while
result cards scroll between it and the search controls.
Select a result to view its full text in the detail panel. Copy its text or
open the participant; message results can open the original in its conversation.
For final-review text, use the final-review workflow's checked copy action.

## Original media

Use **Add original media** in the message panel, or **Attach media** on a message.
Choose an image, audio or video file and optionally select one of this
participant's messages in the search dialog. Linked files appear with that
message; unlinked files appear in the timeline at upload time. Imports retain
their original ambiguous timestamps, so timeline order is based on when records
were added, not inferred dates. The timeline is paginated.
The participant's **Media library** supports filename search and file-type
filters (image, audio, video, or a specific format), viewing,
playback, downloading, linked-message navigation and deletion. Images and videos
can also be opened in a larger dialog.
Search controls and pagination stay visible while the media grid scrolls.

The workspace keeps original bytes and SHA-256 hashes in SQLite. It supports
JPEG, PNG, GIF, WebP, HEIC/HEIF, MP3, M4A, Opus, Ogg, WAV, WebM, MP4, 3GP,
and QuickTime originals; playback depends on the browser and codec. Unsupported
playback can still be downloaded. SVG and other file types are not accepted.
Uploads are limited to 250 MiB each by default. Set
`RESEARCH_ETHNOGRAPHY_MEDIA_MAX_BYTES` to a positive byte count up to 900 MiB,
then restart the app (and recreate the Compose container if applicable).
Upload and export need free disk space for temporary files and SQLite journals.
Temporary files are unencrypted, use the data directory, and are closed on
completion, failure or disconnect; filesystem snapshots may retain copies.
No media is analyzed or sent to external providers.

## Delete messages or media

Use the message action button for **Delete message**, the action button beside
the conversation search for **Select messages to delete** or **Clear full
chat**, or **Delete media** in the repository. Review the impact and type the exact
participant pseudonym, or the full participant ID if unnamed. These operations
are irreversible and do not require an archive. Deleting a message also deletes
its attached media, linked notes, generated work that references it, and
dependent reviews and actions. Unsaved note and workflow edits are discarded
when these views refresh. Clearing the chat also removes all participant media,
including unlinked files, and unfinished imports.

Deleting an imported message removes the entire original WhatsApp source file,
but keeps the other parsed messages. The removed source cannot be downloaded or
re-imported unchanged while its import record remains. Existing backups,
exports, provider copies, journals and storage snapshots are not removed;
forensic erasure cannot be guaranteed.

## Encrypted backup and isolated restore

Select **Backup & restore**, enter and repeat a strong passphrase of at least
12 characters, and save the encrypted backup. The app reads the saved file back
to verify it. Save the displayed recovery key separately in your password
manager before closing. Either that key or the backup's passphrase can unlock
that backup. A new backup gets a new recovery key; changing the passphrase does
not change older backups. If both credentials for a backup are lost, the backup
cannot be recovered.

The backup contains a consistent SQLite snapshot, including original media,
imports, notes, versions and the researcher account. Browser sessions and
login-attempt state are excluded; environment credentials are not included.
The format uses AES-256-GCM and a scrypt-derived passphrase key. Plaintext
credentials and the recovery key are not stored in the workspace or backup.
The snapshot limit is 64 GiB minus 32 bytes. Make backups manually; scheduling
is deferred.

To restore, select the backup, enter its passphrase or recovery key, and choose
a parent directory. After authentication and integrity checks, the app writes a
verified **unencrypted** `research.sqlite3` into a newly named
`recovered-workspace-*` subdirectory. The running workspace is not replaced.
Use a separate application instance configured with that directory to inspect
the result; log in with the account password from the backup. A restore can
bring back records deleted since the backup was made. It does not merge changes.
The save and directory pickers require a supported Chromium-based browser in a
secure context.

The researcher account has no built-in password reset or change. Keep its
password safely: without it, you cannot sign in to the existing or restored
workspace. The backup passphrase and recovery key do not replace the account
password.

Ensure sufficient free disk space for the database and multiple temporary
copies. Temporary snapshots and the restored database are unencrypted;
filesystem snapshots and journals may retain copies after cleanup. Protect
both the server data directory and the chosen restore directory.

## Translation and response review

Save study settings, select a participant, and open **Translate & draft**. The
four stages are message translation, response drafting, response
translation, and final review. The horizontal stage navigation stays at the top
and **Previous stage** / **Next stage** stay at the bottom while the work area
scrolls. Navigate between stages or source records without losing unsaved edits;
changing stages does not request processing. Use **Provider settings** in the
navigation rail to configure providers separately and return to your work.
Study revision and new-work actions sit beside **Show list** / **Hide list** in
the stage header. Consent notices stay below that header; a missing study also
shows a fixed notice. On short screens the notice area can scroll independently.
Providers are disabled by default. Enabling one and confirming a
request can transmit the selected original text and, for drafts, study context
to DeepL or OpenAI. Text may contain identifiers. Consent overrides are
explicit and audited; they are not consent or institutional approval. Provider
terms, region, account, model, and institutional requirements must be approved
before real-data use.

Select an original in the searchable, paginated left-hand message list to see
its translations and version histories. This list runs newest first by recorded
entry/import date, with import sequence as a tie-breaker; ambiguous WhatsApp
source timestamps are not interpreted. **New translation** opens a modal;
opening it does not send text. On narrow screens, use **Show list** to choose a
source. Original text remains unchanged, and retranslation uses the immutable
source rather than an edited translation.
The other stages have searchable draft or final-review lists. Response
translations belong to the exact response-draft version, not to a single
participant message. Superseded draft versions with translations remain
available for historical review; new translation requests and final reviews
require current approved drafts.
The right-hand **Immutable approved draft** panel shows only the active current
approved version. Unapproved or superseded sources show an empty state, even
when their historical translations remain available. Use **Show approved draft**
to open the panel on narrow screens.
Use **New response draft** in the header to open a modal, then its searchable
participant-specific dialog to choose up to 100 message excerpts. Selection remains across search results and
pages; review the selected messages before confirming. Note links use the same search dialog.
Workflow errors and warnings appear as dismissible notifications; provider
safety guidance and consent override controls remain visible.
Review, edit, approve, reject, or re-translate
without overwriting earlier versions. A final French review links the approved
draft and optionally the approved source English and French translations.
Select **New final review** in the header to create one, or choose a saved review
in the list. Clear icons reset individual inputs; clearing the draft selection
also clears dependent translation selections without erasing French text.
**Clear all inputs** clears unsaved work after confirmation, never saved reviews.
On a saved current review, **Attach to conversation** adds a linked immutable
review entry to the chat. It does not create an original message or mark the
review sent. **Open final review** in that entry returns to its review. Links
survive backups and are removed with dependent reviews during deletion.
Copy the reviewed text, send it manually in WhatsApp, and record the
researcher-entered sent time and optional note. The application never sends to
WhatsApp. Clipboard access requires a browser secure context such as localhost.

Provider processing does not hold a database write lock during the network
request. Conflicting consent/profile changes, participant deletion, provider
settings changes, or another request to the same provider return a retryable
error while processing is in progress. The data directory must support OS
advisory file locks, including when shared by multiple app processes.

## Permanently delete a participant

Open **Details** and select **Delete participant**. First choose a
location and save the complete, unencrypted ZIP archive. The app reads the saved
file back and verifies it before enabling deletion. Type the exact participant
pseudonym, or the full participant ID if there is no pseudonym, and confirm.
If participant records change after the archive is prepared, save a new archive.
Cancelling, a failed save, or an unsupported browser blocks deletion. The save
dialog requires a supported Chromium-based browser in a secure context.

The archive contains participant records, all draft/approved/rejected versions,
reviews and actions, associated audit events, referenced study revisions, and
exact imported source files and media. `participant.json` describes the records
and references original import files in `originals/` and media in `media/`.
This archive is not an implemented restore
feature. Deletion removes the participant's records from the active workspace;
shared study settings remain. Existing exports, backups, provider copies, and
the new archive remain and must be managed separately. SQLite secure deletion is
enabled for the operation, but storage snapshots, journal copies, and physical
media may retain data; forensic erasure cannot be guaranteed.

## Permanently delete the study

Open **Study settings** and choose **Delete study**. Save and verify a fresh
encrypted workspace backup, save its recovery key separately, and type the
current study title exactly. Deletion removes the study, its revisions, all
participants and their associated records from the active workspace. The
researcher account, sessions, and provider settings remain. If study records
change after the backup, save a new one. Active provider requests must finish
before deletion. Existing backups, exports, provider copies, journals, and
storage snapshots remain and must be managed separately; forensic erasure is
not guaranteed. The save picker requires a supported Chromium-based browser.

Provider credentials are read from the server environment as `DEEPL_API_KEY` and
`OPENAI_API_KEY`; OpenAI also requires an explicitly selected `OPENAI_MODEL`.
No model or credential is configured by default. Docker Compose passes these
environment variables through when set; container environment values may be
visible to users with Docker access. Do not put credentials in source files or
use live credentials for development. Provider calls are only made after an
explicit request, and only mock providers were used in the checks below.

## Export

Choose **Export**, select up to 50 participants and a text, Word, or PDF format,
then preview before downloading a ZIP. The ZIP contains one document per
participant and available original WhatsApp `.txt` and media files as companions. Documents
include originals, research context, notes, tags, approved translation and draft
versions, and final sent responses; unapproved or rejected versions and unsent
reviews are excluded. Provider-generated draft metadata is labeled as not
independently approved. Word and PDF embed valid JPEG/PNG images of up to
10 MiB and 20 million pixels; other originals remain available as companion
files. A 100 MiB uncompressed content limit applies to document text and
WhatsApp imports, not to media companions. Browsers with a save-file picker
stream the ZIP to the chosen file; other browsers may buffer it in memory.

Exports are **not encrypted** and can contain identifying information. Store and
share them securely; deleting workspace data will not delete existing copies.
The server constructs export and deletion ZIPs in temporary files within the
data directory and closes them after delivery or disconnect. Ensure that
directory has sufficient free space and appropriate access controls; temporary
files and storage snapshots are not guaranteed to be securely erased.
PDF and Word preview explicitly reject unsupported control characters; PDF also
rejects characters missing from its available font rather than silently dropping
them. Word and PDF render line endings as document line breaks; use plain text
when a document format cannot represent the source.

## Import a conversation or paste a message

Select a participant, then choose **Import WhatsApp .txt** in the message-entry
card and select an export (maximum 10 MiB). Closing the import dialog preserves
the current review while the participant remains open. Leaving the participant
or signing out warns before discarding an unfinished review.
Review all pages of the source-order preview and assign each sender label to the researcher
or participant before confirming. Timestamps are shown exactly as exported;
they are not interpreted as a particular date format or timezone. System entries
and omitted-media placeholders remain visible. Add media separately; the `.txt`
file does not contain the original media.
The original file is retained and can be downloaded from the preview unless
an imported message was deleted. Reuploading
the exact same file for the same participant opens the existing import instead
of duplicating it. Unsupported formats or encodings are retained for review but
cannot be confirmed.

To enter only a participant's response, use **Add an original message**, keep
**Participant** selected, and paste the text. No message is sent to WhatsApp.

## Conversation-first design preview

Open `http://127.0.0.1:8080/mock` with Docker Compose, or
`http://127.0.0.1:5173/mock` when running the frontend locally. After updating
the source, rebuild the Docker app with `docker compose up --build -d`.

This separate design preview uses synthetic examples only. Participant search,
navigation, workflow stages, and message translation toggles are local to the
page; changes are not saved. It does not access the workspace, call providers, or
send messages. Disabled controls and media placeholders are illustrative, not
working features. The live workspace at `/` now uses the approved
conversation-first layout; the preview remains available for comparison.

## Notes and tags design preview

Open `http://127.0.0.1:8080/mock/notes` with Docker Compose, or
`http://127.0.0.1:5173/mock/notes` when running the frontend locally. Rebuild
the Docker app after updating the source.

This separate preview uses synthetic participants, notes, and participant-level
tags. Search and scrolling work locally, and the note input accepts a temporary
draft, but nothing is saved or sent. Note creation, message linking, and tag
creation are disabled. The live notes and tags view at `/` now uses the approved
layout; the preview remains available for comparison.

## Translation and drafting design preview

Open `http://127.0.0.1:8080/mock/workflow` with Docker Compose, or
`http://127.0.0.1:5173/mock/workflow` when running the frontend locally. Rebuild
the Docker app after updating the source.

This separate preview uses synthetic participants, messages and versions.
Stage navigation, message selection, search, version history and the new
translation dialog are interactive. Text edits are temporary and are discarded
on reload or participant change. Saving, approval and provider actions are
disabled; nothing is sent or saved. The live translation and drafting workflow
uses the approved layout; the preview remains available for comparison.

## Run with Docker Compose

From the project directory:

```powershell
docker compose up --build -d
```

Open `http://127.0.0.1:8080`. Data is stored in the `research_data` Docker
volume and persists across container restarts. Stop the app with
`docker compose down`; do not add `--volumes` unless you intend to permanently
delete the stored data.
The host port is published only on localhost, but Docker network egress is not
blocked. Other containers or processes with access to the container network may
be able to reach the app; do not attach untrusted containers or treat host
port binding as network isolation. Use synthetic data until the deployment and
provider conditions have been documented and reviewed.

The database automatically upgrades to schema version 6 on startup. Schema-5
backups remain restorable and upgrade when opened in this version. Older app
versions reject this schema; retain an independently verified copy before
upgrading. Backup restore writes to a separate browser-selected directory; it
does not replace the Docker volume.

The same session timeout environment variables documented below may be set in
PowerShell before running `docker compose up`. Recreate the container for changed
settings to take effect.

## Run locally on Windows

Start the API in one PowerShell terminal:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Start the UI in another terminal:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. On first use, create the single researcher
account. The local SQLite database is stored under
`%LOCALAPPDATA%\RemoteEthnography` by default. Set
`RESEARCH_ETHNOGRAPHY_DATA_DIR` to use another local directory.
On Windows, directory permissions are inherited; the app does not set a private
ACL. Ensure the data directory and recovery destinations are accessible only to
the intended account.

The server binds to loopback only. The session idle timeout defaults to 10
minutes and the maximum age to 30 days. Configure them with
`RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS` and
`RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS`. The default Vite origins are
allowlisted; if using another development origin, add it to
`RESEARCH_ETHNOGRAPHY_ALLOWED_ORIGINS` as a comma-separated list of full
loopback origins.
Keep access logging disabled in Uvicorn and any reverse proxy: search terms and
record identifiers can appear in request URLs.

## Checks

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app

Set-Location ..\frontend
npm ci
npm run build
```

See the human trackers in [agents/progress.md](agents/progress.md) and
[agents/task-tracker.md](agents/task-tracker.md) for milestones and blockers.
