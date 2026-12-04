HTTP API
========

The API is mounted at ``/api``. Interactive OpenAPI documentation is available
at ``/docs`` on the running FastAPI server (for local development,
http://127.0.0.1:8000/docs). The OpenAPI schema is at ``/openapi.json``.
The browser application uses the same endpoints; the generated Python
reference in :doc:`backend-reference` documents their implementations.

Authentication and requests
---------------------------

The service validates loopback Host and client IP. State-changing requests
require an ``Origin`` header, including setup and login. A supplied origin must
be a valid loopback HTTP(S) origin matching the request host or an allowed
development origin. Setup and login establish an HttpOnly, SameSite=Strict
``research_session`` cookie and return a ``csrf_token``. Later authenticated
writes also require that value in ``X-CSRF-Token``; send the session cookie
with the request. ``GET /api/auth/session`` returns the current token.

The session is invalidated on logout, expiration, or a successful new login.
Default idle expiry is 10 minutes and maximum age is 30 days. HTTP 401 means
authentication is required or expired; 403 can indicate local-origin, CSRF,
confirmation, or policy rejection. Check the response ``detail``. A 409
usually indicates a stale preview/version or a conflicting operation; review
the current state before retrying.

Example: add and find a message
-------------------------------

After signing in, use the session cookie and CSRF token returned by the
service for writes. For example, a client can create a synthetic participant
and then submit a message using the returned participant ID:

.. code-block:: http

   POST /api/participants HTTP/1.1
   Origin: http://127.0.0.1:8000
   Cookie: research_session=<session-cookie>
   X-CSRF-Token: <session-csrf-token>
   Content-Type: application/json

   {"pseudonym":"Synthetic","preferred_language":"fr","consent_status":"unknown"}

.. code-block:: http

   POST /api/participants/<participant-id>/messages HTTP/1.1
   Origin: http://127.0.0.1:8000
   Cookie: research_session=<session-cookie>
   X-CSRF-Token: <session-csrf-token>
   Content-Type: application/json

   {"sender":"participant","original_text":"Synthetic message","source_timestamp":null}

The message response contains its ID and original text. With the same session
cookie, ``GET /api/search?q=synthetic&participant_id=<participant-id>``
returns matching previews. Use a result's ``kind`` and ``record_id`` with
``GET /api/search/detail`` to retrieve its full ``content``. These examples
are illustrative HTTP messages, not shell commands; do not put real passwords,
session cookies, or CSRF tokens in source files or logs.

Endpoint groups
---------------

``GET /api/health`` reports liveness. ``/api/auth/status``, ``/setup``,
``/login``, ``/session``, and ``/logout`` manage the single account and
session. Authentication and health checks still enforce local access where
implemented; do not treat localhost binding as a substitute for host policy.

The main data routes are:

* ``/api/participants``: list/create participants, fetch or update profiles,
  update consent, and create/list original messages.
* ``/api/participants/{participant_id}/messages/page``: bounded pages,
  case-insensitive search, selectable-only filtering, oldest/newest ordering,
  latest page, and message focus. Maximum page size is 100. Ordering uses
  recorded creation/import time, not interpreted WhatsApp timestamps.
* ``/api/participants/{participant_id}/timeline``: paginated messages,
  standalone media, and linked final reviews; message items include attachments.
* ``/api/imports/whatsapp-text``: submit a participant ID, filename, and
  base64 original bytes; retrieve preview and source at ``/api/imports/{id}``
  and ``/source``, then confirm with ``sender_mapping`` at ``/confirm``.
* ``/api/study`` and ``/api/participants/{participant_id}/notes`` and
  ``/tags``: study revisions and participant-scoped research records.
* ``/api/participants/{participant_id}/media``: list and upload originals;
  ``/{media_id}`` streams an original and supports a single byte range.
  Uploads use ``X-Media-Filename``, ``X-Media-Type``, and optionally
  ``X-Media-Message-Id`` headers.
* ``/api/search``: query ``q`` with optional participant, consent, tag, and
  date filters. The result contains ``results``, ``offset``, ``limit``,
  ``has_more``, and ``truncated``. Fetch complete text with
  ``/api/search/detail`` using ``participant_id``, ``record_id``, and ``kind``.
  Pages from separate requests are not a stable snapshot when records change.
* ``/api/provider-settings/{provider}`` and participant ``/translations``,
  ``/drafts``, and ``/final-reviews`` routes: configure providers and work with
  versioned artifacts, review links, and manual action records.
* ``POST /api/exports/preview`` followed by ``POST /api/exports``: review a
  manifest and use its checksum in a confirmed download request. A changed
  snapshot returns 409. Export ZIPs are unencrypted.
* ``/api/backups`` and ``/restore``: create an encrypted backup or prepare
  an isolated recovered database. ``/delete-study`` requires a fresh backup
  snapshot and explicit confirmation.
* Participant ``/deletions/preview`` and ``/deletions/commit`` handle selected
  conversation records; ``/deletion-archive`` and ``/delete`` handle the
  guarded participant deletion workflow.

The generated OpenAPI schema is the authoritative reference for exact request
fields, response shapes, and validation rules. It is generated from the
running application version.
