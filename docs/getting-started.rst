Getting started
===============

Choose Docker Compose or the local development setup below. Both expose the
workspace only on the local host by default. Use synthetic data for the
current pilot.

Docker Compose
--------------

From the project directory in PowerShell, with Docker running::

   docker compose up --build -d

Open http://127.0.0.1:8080. The ``research_data`` Docker volume persists data.
Stop the app with ``docker compose down``. Do **not** add ``--volumes`` unless
you intend to remove the stored data. Docker's container network and outbound
network access are not isolated by the localhost host-port binding.

Local development on Windows
----------------------------

Start the API in a PowerShell terminal from the project directory::

   Set-Location backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log

Start the frontend in a second terminal from the project directory::

   Set-Location frontend
   npm ci
   npm run dev

Open http://127.0.0.1:5173. Vite proxies ``/api`` to the API on port 8000.
Keep access logs disabled: search terms and record identifiers can occur in
request URLs. Keep the service on loopback; the application is not designed
as a publicly exposed service.

First use
---------

Create the single researcher account when prompted. The password must contain
at least 12 characters. Store it safely: there is no built-in password reset
or change, and a backup recovery key does not replace the account password.
Sign in, save study settings, and create a participant before adding messages.
See :doc:`user-guide` for the workflow.

Local data and configuration
----------------------------

On Windows, the default database is
``%LOCALAPPDATA%\RemoteEthnography\research.sqlite3``. Set
``RESEARCH_ETHNOGRAPHY_DATA_DIR`` before starting the API to use a different
directory. Windows permissions are inherited; protect the data directory and
recovery destinations with appropriate operating-system permissions. In
Compose, the database resides in the ``research_data`` volume.

The API reads these environment variables at runtime:

.. list-table::
   :header-rows: 1
   :widths: 35 25 40

   * - Variable
     - Default
     - Purpose
   * - ``RESEARCH_ETHNOGRAPHY_DATA_DIR``
     - Platform data directory
     - SQLite database, locks, and temporary files.
   * - ``RESEARCH_ETHNOGRAPHY_IDLE_TIMEOUT_SECONDS``
     - ``600``
     - Session idle timeout; must be positive.
   * - ``RESEARCH_ETHNOGRAPHY_MAX_SESSION_AGE_SECONDS``
     - ``2592000``
     - Maximum session age in seconds; must be positive.
   * - ``RESEARCH_ETHNOGRAPHY_MEDIA_MAX_BYTES``
     - ``262144000``
     - Per-file media limit; positive and at most 900 MiB.
   * - ``RESEARCH_ETHNOGRAPHY_ALLOWED_ORIGINS``
     - Additional origins unset
     - Comma-separated full loopback origins for local development.
   * - ``DEEPL_API_KEY``, ``OPENAI_API_KEY``, ``OPENAI_MODEL``
     - Unset
     - Server-side provider credentials and the explicitly selected OpenAI model.

The default development origins on port 5173 are already allowed. Compose
explicitly passes the timeout, media limit, and provider variables; its data
directory is ``/data``. Recreate the container after changing its environment.
The current pilot requires providers to remain disabled and live credentials
not to be supplied. Environment variables and Compose configuration can be
visible to others with access to the host or Docker.
