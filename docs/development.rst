Development and documentation
=============================

Build the documentation
-----------------------

From the project directory in PowerShell, create the backend environment and
install its application dependencies as described in :doc:`getting-started`.
Then install the separate documentation dependencies and build HTML::

   .\backend\.venv\Scripts\python.exe -m pip install -r docs\requirements.txt
   .\backend\.venv\Scripts\python.exe -m sphinx -n -W --keep-going -b html docs docs\_build\html

Open ``docs\_build\html\index.html`` in a browser. The generated directory
is ignored by version control and can be regenerated from the tracked
``docs`` sources. The build imports backend modules to collect Python
docstrings, so application dependencies must be installed as well as Sphinx
and the Furo theme listed in the documentation requirements.
It does not start the FastAPI lifespan or require an active workspace.

Update the guides when behavior, configuration, or operational safeguards
change. Backend reference pages use Sphinx autodoc; frontend component
responsibilities are documented in :doc:`frontend` and JSDoc in the source.
Docstrings on FastAPI routes and Pydantic models can also appear in the
generated OpenAPI documentation.

Validation
----------

From the project directory::

   Set-Location backend
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\python.exe -m compileall -q app
   Set-Location ..\frontend
   npm run build

Use synthetic data and fake provider adapters in tests. Tests use isolated
temporary data directories; do not point them at a real workspace. For
development setup use ``npm ci`` from ``frontend`` before the frontend build.
The human milestone and task trackers are in the project's ``agents`` folder.
