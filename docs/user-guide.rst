Researcher guide
================

Participants and conversations
------------------------------

Use the navigation rail to open study settings and save a study title and
context; every save creates a new revision. Create a participant and use
**Details** to manage pseudonym, preferred language, and consent. Withdrawal
retains existing records; it is not deletion.

In **Conversation**, enter a participant or researcher message in **Add an
original message**. Paste only the participant's response when a full export
is not needed. Text is preserved as entered; the application does not send
the message. Navigate the paginated conversation with **Previous messages**,
**Next messages**, and **Jump to latest**.

For a full WhatsApp export, select **Import WhatsApp .txt**, choose a text
file up to 10 MiB, review its entries and map each sender label to participant
or researcher before confirming. Timestamps are retained as text, not
interpreted. System entries and omitted-media placeholders are preserved;
attach original media separately. Exact duplicate files for the same
participant reuse the existing import. Unsupported formats or encodings are
retained for review and cannot be confirmed while warnings remain.

Notes, tags, media, and search
------------------------------

In **Notes & tags**, search existing notes or enter a new note at the bottom.
Notes may optionally link to one of the participant's messages. Tags belong to
the participant, not individual notes.

Use **Add original media** or a message's **Attach media** action to upload
image, audio, or video originals. Media may be linked to a message or left
standalone. The **Media library** filters by filename and type and supports
viewing, downloading, linked-message navigation, and deletion. Browser codec
support determines playback. Uploading does not analyze media.

**Search workspace** searches participant pseudonyms, messages, notes, tags,
generated versions, final reviews, and send notes. Filter by participant,
consent, tag, or UTC record date. Imported messages use their import date,
not the ambiguous exported timestamp. Select a result to inspect its complete
text, copy it, or open the associated participant or original message.
Final reviews must be copied through the checked final-review workflow.

Translation and response drafting
---------------------------------

The current pilot keeps providers disabled. If external processing is later
approved, configure server-side credentials, enable the relevant provider in
**Provider settings**, and save study settings. Each request requires explicit
confirmation; non-obtained consent is blocked unless the configured warning
policy and an explicit per-request override both permit it. An override is
not consent or institutional approval. Provider calls can transmit selected
text and, for drafts, study context.

Open **Translate & draft** and work through the four stages:

#. Select an original and use **New translation** to request a draft
   translation. Review or edit it and approve a version.
#. Use **New response draft**, select up to 100 message excerpts, and review
   the generated suggestion. Approve an appropriate version.
#. Translate the current approved response draft and review its translation.
#. Create a final review based on a current approved draft and, optionally,
   compatible current approved translations. Copy it using the checked
   action, send it manually in WhatsApp, and record the time and optional note.

Original text is not overwritten. Edits and retranslations create versions.
An attached final review is a linked immutable timeline entry, not an original
message or a send record. Later changes to approved source versions can make
a final review stale and block copy or action recording.

Export and removal
------------------

Under **Export**, select up to 50 participants and a text, Word, or PDF
format. Review the preview before downloading the ZIP. It contains participant
documents and available original import and media files. Exports are
unencrypted. If records change after preview, preview again.

Message and media deletion requires reviewing impact and typing the exact
participant pseudonym or, if absent, full participant ID. Deleting a message
also removes linked dependent work; deleting an imported message removes the
original import file while retaining other parsed messages. Participant
deletion additionally requires saving and verifying a complete unencrypted
archive. Study deletion requires a freshly verified encrypted backup, its
saved recovery key, and the exact study title. Existing backups, exports,
provider copies, and storage snapshots are not removed. See
:doc:`safety-and-recovery` before deleting anything.
