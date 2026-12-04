Architecture
============

The browser is a React/TypeScript single-page application. It calls a
same-origin FastAPI service under ``/api``; Vite proxies this path in local
development and the Compose deployment serves the built frontend through
nginx. FastAPI uses a local SQLite database. Original media bytes are stored
in SQLite, not analyzed, and may be streamed for playback or export.

.. code-block:: text

   Browser (React) --> /api (FastAPI) --> SQLite and temporary files
                              |
                              +--> DeepL / OpenAI, only after explicit request

Provider access is disabled by default, but outbound network access is not
blocked. The application does not send WhatsApp messages.

Data and lifecycle
------------------

``app.main.lifespan`` initializes the core schema and applies the research,
workflow, media, deletion, and conversation-link migrations in order. The
current schema is version 6; unsupported newer databases are rejected. A
schema-5 backup can be restored and upgraded on startup. Make an independently
verified backup before an upgrade.

Participant IDs scope messages, imported entries, notes, tags, media, and
workflow records. Source text and media are kept separate from generated
artifacts. A generated artifact contains a source snapshot, provider/model,
study revision, and immutable versions; edits append versions. Final reviews
link approved versions and can be linked to the timeline without creating an
original or sending a message. The search detail endpoint checks participant
and kind before returning full content.

Database connections enable foreign keys and use transactional contexts.
Provider operations record intent and check policy before the external call;
they do not hold a SQLite write transaction while waiting for the provider.
Cross-process file locks guard participant and provider operations. Conflicting
operations receive HTTP 409 and should be retried after processing finishes.
Regeneration checks its base version again after the call.

Backend modules
---------------

* ``app.main`` registers routers and migrations.
* ``app.auth`` enforces local host/client/origin checks, sessions, and CSRF.
* ``app.database`` owns database location, connections, core schema, and audit.
* ``app.participants``, ``app.imports``, and ``app.research`` manage source
  conversations, imports, study revisions, notes, and tags.
* ``app.workflows`` coordinates providers, versions, final reviews, and actions;
  ``app.processing_lock`` supplies operation guards.
* ``app.media``, ``app.search``, and ``app.exports`` manage original media,
  scoped search, and reviewed export archives.
* ``app.backups``, ``app.participant_deletion``, and
  ``app.conversation_deletion`` implement recovery and guarded deletion.
* ``app.archive_response`` streams temporary ZIP archives and closes them on
  completion or disconnect.

See :doc:`backend-reference` for generated Python reference documentation and
:doc:`frontend` for component responsibilities.
