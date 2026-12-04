Backend Python reference
========================

This reference is generated from the Python modules and their docstrings.
Public route functions are normally invoked through FastAPI, which supplies
request objects and authentication dependencies; call the HTTP API rather
than calling route functions directly from a client. Private helpers are
included for maintainers and are not stable public interfaces.

Application and security
------------------------

.. automodule:: app.main
   :members:
   :private-members:

.. automodule:: app.auth
   :members:
   :private-members:

.. automodule:: app.database
   :members:
   :private-members:

.. automodule:: app.processing_lock
   :members:
   :private-members:

Research and conversations
--------------------------

.. automodule:: app.participants
   :members:
   :private-members:

.. automodule:: app.imports
   :members:
   :private-members:

.. automodule:: app.research
   :members:
   :private-members:

.. automodule:: app.search
   :members:
   :private-members:

Workflow and media
------------------

.. automodule:: app.workflows
   :members:
   :private-members:

.. automodule:: app.media
   :members:
   :private-members:

Export, backup, and deletion
----------------------------

.. automodule:: app.exports
   :members:
   :private-members:

.. automodule:: app.backups
   :members:
   :private-members:

.. automodule:: app.participant_deletion
   :members:
   :private-members:

.. automodule:: app.conversation_deletion
   :members:
   :private-members:

.. automodule:: app.archive_response
   :members:
   :private-members:
