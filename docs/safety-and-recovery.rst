Safety, backup, and recovery
============================

Data boundaries
---------------

The workspace is designed for local use by one researcher. Original messages,
imports, and media are stored separately from derived versions. Media analysis
is not implemented. Audit records avoid participant content, but application
data, temporary files, URLs, backups, and exports can still be sensitive.
Protect filesystem access and keep server and proxy access logs disabled.

Localhost binding does not block outbound connections or necessarily prevent
other containers on the same network from reaching the service. Enabling a
provider can send selected text externally after explicit confirmation. Review
consent, provider terms, region, account, model, and institutional requirements
before real-data use. The current pilot uses synthetic data, disabled
providers, and no live credentials.

Back up
-------

#. Open **Backup & restore**.
#. Enter and repeat a passphrase of at least 12 characters and save the
   encrypted backup. The app reads back the saved file to verify it.
#. Save the displayed recovery key separately, such as in a password manager,
   and acknowledge that it has been saved before closing.

Either the backup passphrase or its unique recovery key can decrypt that
backup. Losing both makes that backup unrecoverable. A new backup has a new
key; changing a passphrase does not modify older backups. Backups are manual
and contain the database, originals, and researcher account, but exclude
sessions, login attempts, and environment credentials.

Restore without replacing the active workspace
----------------------------------------------

Select the encrypted backup and enter its passphrase or recovery key. Choose
a parent directory. After authentication and integrity checks, a verified
**unencrypted** ``research.sqlite3`` is saved in a newly named
``recovered-workspace-*`` directory. The active database is not changed and
no merge occurs. Configure a separate application instance to use that
directory and sign in using the researcher account password from the backup.
Restoring can bring back previously deleted data.

Saving backups, restoring, and participant deletion require supported
Chromium-based file or directory pickers in a secure context. Ensure enough
free disk space for the database and temporary copies. Temporary snapshots,
restores, exports, and participant archives may be unencrypted. Filesystem
journals and snapshots can retain copies after cleanup.

Deletion is not forensic erasure
--------------------------------

Deletion affects the active workspace, not previously saved backups,
exports, archives, provider copies, or filesystem snapshots. Participant
archives and exports are unencrypted and are not an automatic restore
feature. Store and dispose of copies according to your requirements.
