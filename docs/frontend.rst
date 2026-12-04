Frontend reference
==================

The frontend lives in ``frontend/src``. It uses React, TypeScript, Vite, and
Lucide icons. Named components and handlers have JSDoc in their source; this
page is a navigation and integration guide, not an automatically generated
TypeScript symbol index.

Entry and shared services
-------------------------

``main.tsx`` renders the live app at ``/`` and isolated synthetic previews at
``/mock``, ``/mock/notes``, and ``/mock/workflow``. Mock interactions are not
saved and do not call providers. ``App.tsx`` initializes authentication,
tracks an unfinished import, and renders ``Workspace`` or the sign-in form.

``api.ts`` exposes ``apiResponse`` for raw responses and ``api<T>`` for JSON.
Both use same-origin credentials; writes pass the CSRF token explicitly.
``ApiError`` includes the HTTP status. ``getSession`` normalizes the session
response; ``errorText`` produces a user-facing error. ``Toast.tsx`` provides
notifications through ``ToastProvider`` and ``useToast``. ``types.ts``
defines shared API data shapes; ``format.ts`` supplies display helpers.

Live component map
------------------

* ``features/Workspace.tsx`` owns participant selection, workspace navigation,
  authentication errors, and shared dialogs. ``Conversation.tsx`` coordinates
  a participant's timeline and views.
* ``features/StudySettings.tsx``, ``ParticipantDetails.tsx``,
  ``CreateParticipant.tsx``, and ``Auth.tsx`` manage study, participant, and
  account forms.
* ``WhatsAppImportReview.tsx`` stages and confirms imports;
  ``ResearchNotes.tsx`` and ``MessagePicker.tsx`` manage notes, tags, and
  message selection.
* ``Media.tsx`` and ``MediaRepository.tsx`` upload, display, search, and
  navigate media. ``DeleteConversationRecords.tsx`` and
  ``DeleteParticipant.tsx`` provide guarded deletion dialogs.
* ``Workflow.tsx`` coordinates translation, response drafting, version
  editing, and final review. ``features/WorkflowMessages.tsx`` lists original
  sources; ``ProviderSettings.tsx`` controls provider settings.
* ``WorkspaceSearch.tsx`` manages paginated search and full-result details.
  ``WorkspaceExport.tsx`` handles reviewed exports. ``WorkspaceBackup.tsx``
  handles encrypted backup, isolated restore, and guarded study deletion.
* ``ActionMenu.tsx`` and ``ParticipantContext.tsx`` provide shared navigation
  and participant-context UI.

The mock components under ``mock`` use synthetic sample data. They are design
previews rather than live service integrations.

Integration conventions
-----------------------

Callbacks such as ``onError`` and ``onOpen`` are supplied by parent
components. Views that modify data receive the current ``Session`` and pass
its CSRF token to ``api``. Detail requests and paginated lists must respect
participant ownership and handle errors rather than displaying partial
success. Use the existing components and source JSDoc for prop-level details.
